//! Oracle behavior test driving the public iroha_data_model expression API.
//!
//! On the exact-start tree the arithmetic expression types (`Add`, `Subtract`)
//! and their `new`/`len`/`From` impls are hand-written in
//! data_model/src/expression.rs. On the source-only-golden tree the same public
//! items are produced by the `gen_expr_and_impls!` macro. The operand-count
//! behavior is identical on both trees, so this test passes on both while, on
//! the start tree, executing the reviewed hand-written `len` bodies (deleted OLD
//! lines) via the crate's public API.

use iroha_data_model::expression::{Add, Subtract};

#[test]
fn arithmetic_expression_len_counts_operands() {
    // Two raw u32 operands (len 1 each) plus the expression node itself.
    let add = Add::new(2_u32, 3_u32);
    assert_eq!(add.len(), 3, "Add over two raw values must count 3 nodes");

    let subtract = Subtract::new(10_u32, 4_u32);
    assert_eq!(
        subtract.len(),
        3,
        "Subtract over two raw values must count 3 nodes"
    );

    // Nested (2 + 3) - 4: three leaf operands plus the Add and Subtract nodes.
    let nested = Subtract::new(Add::new(2_u32, 3_u32), 4_u32);
    assert_eq!(
        nested.len(),
        5,
        "nested arithmetic expression must count 5 nodes"
    );
}
