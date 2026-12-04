package sessionoracle

import (
	"fmt"
	"testing"

	"github.com/kubewarden/audit-scanner/internal/report"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	policyreport "sigs.k8s.io/wg-policy-prototypes/policy-report/pkg/api/wgpolicyk8s.io/v1alpha2"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestSessionMissingPolicyReport(t *testing.T) {
	scheme := runtime.NewScheme()
	scheme.AddKnownTypes(
		policyreport.SchemeGroupVersion,
		&policyreport.PolicyReport{},
		&policyreport.ClusterPolicyReport{},
		&policyreport.PolicyReportList{},
		&policyreport.ClusterPolicyReportList{},
	)
	metav1.AddToGroupVersion(scheme, policyreport.SchemeGroupVersion)

	store := report.MockNewPolicyReportStore(
		fake.NewClientBuilder().WithScheme(scheme).Build(),
	)
	if store == nil {
		t.Fatal("mock report store is nil")
	}
	_, err := store.GetPolicyReport("missing")
	if err == nil {
		t.Fatal("missing namespace unexpectedly returned a report")
	}

	fmt.Println(`P2P_SIGNATURE={"missing_namespace":"missing","not_found":true,"store_created":true}`)
}
