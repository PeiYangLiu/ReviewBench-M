package sessionoracle

import (
	"bytes"
	"fmt"
	"strings"
	"testing"

	"github.com/mongodb/mongocli/internal/cli/root/mongocli"
	"github.com/spf13/cobra"
)

func TestSessionRootPostRunWithNonTerminalWriter(t *testing.T) {
	var profile string
	root := mongocli.Builder(&profile, []string{"session-probe"})

	ran := false
	root.AddCommand(&cobra.Command{
		Use: "session-probe",
		Run: func(*cobra.Command, []string) {
			ran = true
		},
	})

	var stdout bytes.Buffer
	var stderr bytes.Buffer
	root.SetOut(&stdout)
	root.SetErr(&stderr)
	root.SetArgs([]string{"session-probe"})

	if err := root.Execute(); err != nil {
		t.Fatalf("execute root command: %v", err)
	}
	if !ran {
		t.Fatal("child command did not run")
	}
	if strings.Contains(stderr.String(), "A new version") {
		t.Fatalf("unexpected update notice for non-terminal writer: %q", stderr.String())
	}

	fmt.Println(`P2P_SIGNATURE={"child_ran":true,"update_notice":false}`)
}
