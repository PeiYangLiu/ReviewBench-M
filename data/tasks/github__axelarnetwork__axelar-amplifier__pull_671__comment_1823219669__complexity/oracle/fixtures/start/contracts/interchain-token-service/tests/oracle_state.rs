use std::collections::HashMap;

use cosmwasm_std::testing::{mock_dependencies, mock_env, mock_info};
use cosmwasm_std::from_json;
use interchain_token_service::{
    contract,
    msg::{InstantiateMsg, QueryMsg},
};
use router_api::{Address, ChainNameRaw};

#[test]
fn instantiate_persists_and_queries_its_contracts() {
    let mut deps = mock_dependencies();
    let ethereum: ChainNameRaw = "ethereum".parse().unwrap();
    let avalanche: ChainNameRaw = "avalanche".parse().unwrap();
    let ethereum_address: Address = "0x1234567890abcdef".parse().unwrap();
    let avalanche_address: Address = "0xabcdef1234567890".parse().unwrap();
    let contracts = HashMap::from([
        (ethereum.clone(), ethereum_address.clone()),
        (avalanche.clone(), avalanche_address.clone()),
    ]);

    let response = contract::instantiate(
        deps.as_mut(),
        mock_env(),
        mock_info("creator", &[]),
        InstantiateMsg {
            governance_address: "governance".to_string(),
            admin_address: "admin".to_string(),
            axelarnet_gateway_address: "gateway".to_string(),
            its_contracts: contracts.clone(),
        },
    )
    .unwrap();
    assert_eq!(response.events.len(), 2);

    let one = contract::query(
        deps.as_ref(),
        mock_env(),
        QueryMsg::ItsContract { chain: ethereum.clone() },
    )
    .unwrap();
    assert_eq!(from_json::<Option<Address>>(one).unwrap(), Some(ethereum_address));

    let all = contract::query(deps.as_ref(), mock_env(), QueryMsg::AllItsContracts).unwrap();
    assert_eq!(from_json::<HashMap<ChainNameRaw, Address>>(all).unwrap(), contracts);
}
