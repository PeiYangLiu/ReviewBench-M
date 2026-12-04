use libp2p_gossipsub::{Behaviour, Config, IdentTopic, MessageAuthenticity};
use libp2p_identity::Keypair;

#[test]
fn public_behaviour_subscribes_and_unsubscribes_a_topic() {
    let identity = Keypair::generate_ed25519();
    let mut behaviour: Behaviour = Behaviour::new(
        MessageAuthenticity::Signed(identity),
        Config::default(),
    )
    .expect("construct gossipsub behaviour");
    let topic = IdentTopic::new("reviewbench/oracle");

    assert!(behaviour.subscribe(&topic).expect("subscribe topic"));
    assert!(behaviour.unsubscribe(&topic).expect("unsubscribe topic"));
    assert!(!behaviour.unsubscribe(&topic).expect("repeat unsubscribe"));
}
