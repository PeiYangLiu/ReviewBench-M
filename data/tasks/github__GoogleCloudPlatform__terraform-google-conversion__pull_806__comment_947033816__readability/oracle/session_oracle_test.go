package sessionoracle

import (
	"fmt"
	"strings"
	"testing"

	"github.com/GoogleCloudPlatform/terraform-google-conversion/v2/cai2hcl"
	"github.com/GoogleCloudPlatform/terraform-google-conversion/v2/caiasset"
	"go.uber.org/zap"
)

func TestSessionUnsupportedAssetIsIgnored(t *testing.T) {
	output, err := cai2hcl.Convert(
		[]*caiasset.Asset{
			{
				Name: "//unsupported.googleapis.com/projects/example/things/item",
				Type: "unsupported.googleapis.com/Thing",
			},
			{
				Name: "//cloudresourcemanager.googleapis.com/projects/incomplete",
			},
		},
		&cai2hcl.Options{ErrorLogger: zap.NewNop()},
	)
	if err != nil {
		t.Fatalf("convert unsupported assets: %v", err)
	}
	if strings.TrimSpace(string(output)) != "" {
		t.Fatalf("output = %q, want empty HCL", output)
	}
	fmt.Println(`P2P_SIGNATURE={"hcl":"","unsupported_assets_ignored":true}`)
}
