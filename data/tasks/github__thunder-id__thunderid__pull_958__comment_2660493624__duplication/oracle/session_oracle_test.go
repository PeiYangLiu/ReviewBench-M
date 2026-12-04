package sessionoracle

import (
	"crypto/rsa"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/asgardeo/thunder/internal/system/config"
	"github.com/asgardeo/thunder/internal/system/security"
	"github.com/asgardeo/thunder/internal/user"
)

type acceptingJWTService struct{}

func (acceptingJWTService) Init() error { return nil }
func (acceptingJWTService) GetPublicKey() *rsa.PublicKey { return nil }
func (acceptingJWTService) GenerateJWT(string, string, string, int64, map[string]interface{}) (string, int64, error) {
	return "", 0, nil
}
func (acceptingJWTService) VerifyJWT(string, string, string) error { return nil }
func (acceptingJWTService) VerifyJWTWithPublicKey(string, *rsa.PublicKey, string, string) error {
	return nil
}
func (acceptingJWTService) VerifyJWTWithJWKS(string, string, string, string) error {
	return nil
}
func (acceptingJWTService) VerifyJWTSignature(string) error { return nil }
func (acceptingJWTService) VerifyJWTSignatureWithPublicKey(string, *rsa.PublicKey) error {
	return nil
}
func (acceptingJWTService) VerifyJWTSignatureWithJWKS(string, string) error {
	return nil
}

func TestSessionEmptyCredentialUpdate(t *testing.T) {
	config.ResetThunderRuntime()
	t.Cleanup(config.ResetThunderRuntime)
	if err := config.InitializeThunderRuntime("", &config.Config{}); err != nil {
		t.Fatalf("initialize runtime: %v", err)
	}

	mux := http.NewServeMux()
	if _, err := user.Initialize(mux, nil, nil, nil); err != nil {
		t.Fatalf("initialize user routes: %v", err)
	}
	secure, err := security.Initialize(acceptingJWTService{})
	if err != nil {
		t.Fatalf("initialize security middleware: %v", err)
	}

	request := httptest.NewRequest(
		http.MethodPost,
		"/users/me/update-credentials",
		strings.NewReader(`{"attributes":{}}`),
	)
	request.Header.Set("Authorization", "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJzZXNzaW9uLXVzZXIifQ.")
	request.Header.Set("Content-Type", "application/json")
	response := httptest.NewRecorder()
	secure(mux).ServeHTTP(response, request)

	if response.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, body = %s", response.Code, response.Body.String())
	}
	var body map[string]interface{}
	if err := json.Unmarshal(response.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode response: %v", err)
	}
	code, _ := body["code"].(string)
	if code == "" {
		t.Fatalf("missing error code: %v", body)
	}
	fmt.Printf("P2P_SIGNATURE={\"error_code\":%q,\"status\":400}\n", code)
}
