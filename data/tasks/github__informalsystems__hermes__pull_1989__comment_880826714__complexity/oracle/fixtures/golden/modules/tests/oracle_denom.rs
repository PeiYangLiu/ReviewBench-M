use ibc::applications::transfer::PrefixedCoin;
use ibc_proto::cosmos::base::v1beta1::Coin as RawCoin;

#[test]
fn public_prefixed_coin_round_trips_through_proto() {
    let raw = RawCoin {
        denom: "transfer/channel-0/uatom".to_string(),
        amount: "42".to_string(),
    };

    let coin = PrefixedCoin::try_from(raw).expect("valid prefixed IBC coin");
    assert_eq!(coin.denom.to_string(), "transfer/channel-0/uatom");
    assert_eq!(coin.amount.to_string(), "42");

    let round_trip: RawCoin = coin.into();
    assert_eq!(round_trip.denom, "transfer/channel-0/uatom");
    assert_eq!(round_trip.amount, "42");
}
