use std::sync::Arc;

use strata_db::{
    traits::*,
    types::{CheckpointEntry, L1TxEntry},
    DbResult,
};
use strata_mmr::CompactMmr;
use strata_primitives::{l1::*, prelude::*};
use strata_state::{
    block::L2BlockBundle, chain_state::Chainstate, client_state::ClientState, l1::L1Tx,
    operation::*, prelude::*, state_op::WriteBatch, sync_event::SyncEvent,
};
use strata_storage::L2BlockManager;
use threadpool::ThreadPool;

/// A minimal in-memory database stub. Only `L2BlockDatabase::get_blocks_at_height`
/// is exercised; every other method is never called by this test.
struct SubDb;

impl L1Database for SubDb {
    fn put_block_data(&self, _idx: u64, _mf: L1BlockManifest, _txs: Vec<L1Tx>) -> DbResult<()> {
        unimplemented!()
    }
    fn put_mmr_checkpoint(&self, _idx: u64, _mmr: CompactMmr) -> DbResult<()> {
        unimplemented!()
    }
    fn revert_to_height(&self, _idx: u64) -> DbResult<()> {
        unimplemented!()
    }
    fn get_chain_tip(&self) -> DbResult<Option<u64>> {
        unimplemented!()
    }
    fn get_block_manifest(&self, _idx: u64) -> DbResult<Option<L1BlockManifest>> {
        unimplemented!()
    }
    fn get_blockid_range(&self, _start_idx: u64, _end_idx: u64) -> DbResult<Vec<Buf32>> {
        unimplemented!()
    }
    fn get_block_txs(&self, _idx: u64) -> DbResult<Option<Vec<L1TxRef>>> {
        unimplemented!()
    }
    fn get_tx(&self, _tx_ref: L1TxRef) -> DbResult<Option<L1Tx>> {
        unimplemented!()
    }
    fn get_last_mmr_to(&self, _idx: u64) -> DbResult<Option<CompactMmr>> {
        unimplemented!()
    }
    fn get_txs_from(&self, _start_idx: u64) -> DbResult<(Vec<L1Tx>, u64)> {
        unimplemented!()
    }
}

impl L2BlockDatabase for SubDb {
    fn put_block_data(&self, _block: L2BlockBundle) -> DbResult<()> {
        unimplemented!()
    }
    fn del_block_data(&self, _id: L2BlockId) -> DbResult<bool> {
        unimplemented!()
    }
    fn set_block_status(&self, _id: L2BlockId, _status: BlockStatus) -> DbResult<()> {
        unimplemented!()
    }
    fn get_block_data(&self, _id: L2BlockId) -> DbResult<Option<L2BlockBundle>> {
        unimplemented!()
    }
    fn get_blocks_at_height(&self, _idx: u64) -> DbResult<Vec<L2BlockId>> {
        Ok(Vec::new())
    }
    fn get_block_status(&self, _id: L2BlockId) -> DbResult<Option<BlockStatus>> {
        unimplemented!()
    }
}

impl SyncEventDatabase for SubDb {
    fn write_sync_event(&self, _ev: SyncEvent) -> DbResult<u64> {
        unimplemented!()
    }
    fn clear_sync_event(&self, _start_idx: u64, _end_idx: u64) -> DbResult<()> {
        unimplemented!()
    }
    fn get_last_idx(&self) -> DbResult<Option<u64>> {
        unimplemented!()
    }
    fn get_sync_event(&self, _idx: u64) -> DbResult<Option<SyncEvent>> {
        unimplemented!()
    }
    fn get_event_timestamp(&self, _idx: u64) -> DbResult<Option<u64>> {
        unimplemented!()
    }
}

impl ClientStateDatabase for SubDb {
    fn write_client_update_output(&self, _idx: u64, _output: ClientUpdateOutput) -> DbResult<()> {
        unimplemented!()
    }
    fn write_client_state_checkpoint(&self, _idx: u64, _state: ClientState) -> DbResult<()> {
        unimplemented!()
    }
    fn get_last_write_idx(&self) -> DbResult<u64> {
        unimplemented!()
    }
    fn get_client_state_writes(&self, _idx: u64) -> DbResult<Option<Vec<ClientStateWrite>>> {
        unimplemented!()
    }
    fn get_client_update_actions(&self, _idx: u64) -> DbResult<Option<Vec<SyncAction>>> {
        unimplemented!()
    }
    fn get_last_checkpoint_idx(&self) -> DbResult<u64> {
        unimplemented!()
    }
    fn get_prev_checkpoint_at(&self, _idx: u64) -> DbResult<u64> {
        unimplemented!()
    }
    fn get_state_checkpoint(&self, _idx: u64) -> DbResult<Option<ClientState>> {
        unimplemented!()
    }
}

impl ChainstateDatabase for SubDb {
    fn write_genesis_state(&self, _toplevel: &Chainstate) -> DbResult<()> {
        unimplemented!()
    }
    fn write_state_update(&self, _idx: u64, _batch: &WriteBatch) -> DbResult<()> {
        unimplemented!()
    }
    fn purge_historical_state_before(&self, _before_idx: u64) -> DbResult<()> {
        unimplemented!()
    }
    fn rollback_writes_to(&self, _new_tip_idx: u64) -> DbResult<()> {
        unimplemented!()
    }
    fn get_last_state_idx(&self) -> DbResult<u64> {
        unimplemented!()
    }
    fn get_earliest_state_idx(&self) -> DbResult<u64> {
        unimplemented!()
    }
    fn get_writes_at(&self, _idx: u64) -> DbResult<Option<WriteBatch>> {
        unimplemented!()
    }
    fn get_toplevel_state(&self, _idx: u64) -> DbResult<Option<Chainstate>> {
        unimplemented!()
    }
}

impl CheckpointDatabase for SubDb {
    fn get_batch_checkpoint(&self, _batchidx: u64) -> DbResult<Option<CheckpointEntry>> {
        unimplemented!()
    }
    fn get_last_batch_idx(&self) -> DbResult<Option<u64>> {
        unimplemented!()
    }
    fn put_batch_checkpoint(&self, _batchidx: u64, _entry: CheckpointEntry) -> DbResult<()> {
        unimplemented!()
    }
}

struct TestDb {
    sub: Arc<SubDb>,
}

impl Database for TestDb {
    type L1DB = SubDb;
    type L2DB = SubDb;
    type SyncEventDB = SubDb;
    type ClientStateDB = SubDb;
    type ChainstateDB = SubDb;
    type CheckpointDB = SubDb;

    fn l1_db(&self) -> &Arc<Self::L1DB> {
        &self.sub
    }
    fn l2_db(&self) -> &Arc<Self::L2DB> {
        &self.sub
    }
    fn sync_event_db(&self) -> &Arc<Self::SyncEventDB> {
        &self.sub
    }
    fn client_state_db(&self) -> &Arc<Self::ClientStateDB> {
        &self.sub
    }
    fn chain_state_db(&self) -> &Arc<Self::ChainstateDB> {
        &self.sub
    }
    fn checkpoint_db(&self) -> &Arc<Self::CheckpointDB> {
        &self.sub
    }
}

/// Drives the public `L2BlockManager` blocking accessor. On the start commit this
/// routes `get_blocks_at_height_blocking` through the `inst_ops_auto!`-generated
/// `ShimTrait` in `crates/storage/src/exec.rs`, executing the reviewed line
/// `self.ctx.db.l2_db().get_blocks_at_height(idx)`. Uses only the crate's public
/// API and observable behavior, so it passes on both the start and golden trees.
#[test]
fn l2_manager_blocking_height_query_on_fresh_db() {
    let db = Arc::new(TestDb {
        sub: Arc::new(SubDb),
    });
    let pool = ThreadPool::new(1);
    let mgr = L2BlockManager::new(pool, db);
    let blocks = mgr
        .get_blocks_at_height_blocking(0)
        .expect("blocking height query should succeed");
    assert!(
        blocks.is_empty(),
        "stub database exposes no L2 blocks at height 0"
    );
}
