package consensus

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"testing"
	"time"

	"github.com/jackc/pgx/v4"
	"github.com/oasisprotocol/oasis-core/go/common/crypto/hash"
	consensusAPI "github.com/oasisprotocol/oasis-core/go/consensus/api"
	registry "github.com/oasisprotocol/oasis-core/go/registry/api"
	roothash "github.com/oasisprotocol/oasis-core/go/roothash/api"

	"github.com/oasisprotocol/oasis-indexer/analyzer"
	indexerLog "github.com/oasisprotocol/oasis-indexer/log"
	"github.com/oasisprotocol/oasis-indexer/metrics"
	"github.com/oasisprotocol/oasis-indexer/storage"
)

type sessionSource struct {
	storage.ConsensusSourceStorage
	data *storage.ConsensusAtHeightData
}

func (s *sessionSource) AtHeightData(context.Context, int64) (*storage.ConsensusAtHeightData, error) {
	return s.data, nil
}

func (*sessionSource) Name() string { return "session-source" }

type sessionRow struct{}

func (sessionRow) Scan(dest ...interface{}) error {
	if len(dest) != 1 {
		return fmt.Errorf("unexpected scan destination count: %d", len(dest))
	}
	switch value := dest[0].(type) {
	case *bool:
		*value = true
		return nil
	case *int64:
		return pgx.ErrNoRows
	default:
		return fmt.Errorf("unexpected scan destination: %T", dest[0])
	}
}

type sessionTarget struct {
	storage.TargetStorage
	queries [][]interface{}
}

func (t *sessionTarget) SendBatch(_ context.Context, batch *storage.QueryBatch) error {
	t.queries = batch.Queries()
	return nil
}

func (*sessionTarget) QueryRow(context.Context, string, ...interface{}) storage.QueryResult {
	return sessionRow{}
}

func (*sessionTarget) Name() string { return "session-target" }

func sessionEventName(event analyzer.Event) string {
	return event.String()
}

func TestSessionPublicConsensusAnalyzerStoresTypedEvents(t *testing.T) {
	const height int64 = 42
	source := &sessionSource{
		data: &storage.ConsensusAtHeightData{
			BlockData: &storage.ConsensusBlockData{
				Height:      height,
				BlockHeader: &consensusAPI.Block{Height: height, Time: time.Unix(1, 0)},
			},
			RegistryData: &storage.RegistryData{
				Height: height,
				Events: []*registry.Event{
					{
						TxHash:            hash.NewFromBytes(),
						NodeUnfrozenEvent: &registry.NodeUnfrozenEvent{},
					},
				},
			},
			RootHashData: &storage.RootHashData{
				Height: height,
				Events: []*roothash.Event{
					{
						TxHash:    hash.NewFromBytes(),
						Finalized: &roothash.FinalizedEvent{Round: 7},
					},
				},
			},
			StakingData:    &storage.StakingData{Height: height},
			SchedulerData:  &storage.SchedulerData{Height: height},
			GovernanceData: &storage.GovernanceData{Height: height},
		},
	}
	target := &sessionTarget{}
	logger, err := indexerLog.NewLogger(
		"session",
		io.Discard,
		indexerLog.FmtJSON,
		indexerLog.LevelError,
	)
	if err != nil {
		t.Fatalf("create logger: %v", err)
	}

	main := &Main{
		cfg: analyzer.ConsensusConfig{
			ChainID: "session-chain",
			Range: analyzer.BlockRange{
				From: height,
				To:   height,
			},
			Source: source,
		},
		qf:      analyzer.NewQueryFactory("session_chain", ""),
		target:  target,
		logger:  logger,
		metrics: metrics.NewDefaultDatabaseMetrics("session_consensus"),
	}
	main.Start()

	registryEventName := sessionEventName(analyzer.EventRegistryNodeUnfrozen)
	rootHashEventName := sessionEventName(analyzer.EventRoothashFinalized)
	expected := map[string]string{
		registryEventName: "",
		rootHashEventName: "",
	}
	for _, query := range target.queries {
		for index, value := range query {
			eventType, ok := value.(string)
			if !ok {
				continue
			}
			if _, wanted := expected[eventType]; !wanted || index+1 >= len(query) {
				continue
			}
			body, ok := query[index+1].(string)
			if !ok {
				t.Fatalf("event %s has non-string body %T", eventType, query[index+1])
			}
			expected[eventType] = body
		}
	}

	var registryBody map[string]interface{}
	if err := json.Unmarshal([]byte(expected[registryEventName]), &registryBody); err != nil {
		t.Fatalf("registry event was not stored as JSON: %v", err)
	}
	if _, ok := registryBody["node_id"]; !ok {
		t.Fatalf("registry event body missing node_id: %v", registryBody)
	}

	var rootHashBody struct {
		Round uint64 `json:"round"`
	}
	if err := json.Unmarshal([]byte(expected[rootHashEventName]), &rootHashBody); err != nil {
		t.Fatalf("root hash event was not stored as JSON: %v", err)
	}
	if rootHashBody.Round != 7 {
		t.Fatalf("unexpected finalized round: %d", rootHashBody.Round)
	}

	fmt.Println(`P2P_SIGNATURE={"registry_event":"registry.node_unfrozen","roothash_event":"roothash.finalized","round":7}`)
}
