package sessionoracle

import (
	"context"
	"fmt"
	"slices"
	"strings"
	"testing"

	"github.com/rilldata/rill/runtime/compilers/rillv1"
	"github.com/rilldata/rill/runtime/drivers"
	_ "github.com/rilldata/rill/runtime/drivers/file"
	"github.com/rilldata/rill/runtime/pkg/activity"
	"go.uber.org/zap"
)

func TestSessionLocalFileModelInvalidation(t *testing.T) {
	ctx := context.Background()
	handle, err := drivers.Open(
		"file",
		"default",
		map[string]any{"dsn": t.TempDir()},
		activity.NewNoopClient(),
		zap.NewNop(),
	)
	if err != nil {
		t.Fatalf("open repository: %v", err)
	}
	repo, ok := handle.AsRepoStore("")
	if !ok {
		t.Fatal("file driver did not expose a repository store")
	}

	files := map[string]string{
		"rill.yaml": "",
		"models/orders.yaml": `
type: model
connector: local_file
path: data/orders.csv
invalidate_on_change: true
`,
		"data/orders.csv": "id,amount\n1,10\n",
	}
	for path, contents := range files {
		if err := repo.Put(ctx, path, strings.NewReader(contents)); err != nil {
			t.Fatalf("put %s: %v", path, err)
		}
	}

	parser, err := rillv1.Parse(ctx, repo, "", "", "duckdb")
	if err != nil {
		t.Fatalf("parse project: %v", err)
	}
	name := rillv1.ResourceName{
		Kind: rillv1.ResourceKindModel,
		Name: "orders",
	}
	resource := parser.Resources[name]
	if resource == nil || resource.ModelSpec == nil {
		t.Fatalf("parsed model missing: %#v", resource)
	}
	initialHash, ok := resource.ModelSpec.InputProperties.AsMap()["local_files_hash"].(string)
	if !ok || initialHash == "" {
		t.Fatalf("local file hash missing: %#v", resource.ModelSpec.InputProperties.AsMap())
	}

	if err := repo.Put(
		ctx,
		"data/orders.csv",
		strings.NewReader("id,amount\n1,20\n"),
	); err != nil {
		t.Fatalf("update local data: %v", err)
	}
	diff, err := parser.Reparse(ctx, []string{"/data/orders.csv"})
	if err != nil {
		t.Fatalf("reparse local data: %v", err)
	}
	if !slices.Contains(diff.Modified, name) {
		t.Fatalf("modified resources = %v, want %v", diff.Modified, name)
	}
	updatedHash, ok := parser.Resources[name].ModelSpec.InputProperties.AsMap()["local_files_hash"].(string)
	if !ok || updatedHash == "" || updatedHash == initialHash {
		t.Fatalf("local file hash did not change: %q -> %q", initialHash, updatedHash)
	}

	fmt.Println(`P2P_SIGNATURE={"initial_hash_nonempty":true,"model":"orders","modified_after_data_change":true,"updated_hash_changed":true}`)
}
