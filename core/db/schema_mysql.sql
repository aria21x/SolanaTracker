
CREATE DATABASE IF NOT EXISTS solana_tracker_raw CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS solana_tracker_app CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS solana_tracker_raw.raw_signatures (
    signature VARCHAR(128) PRIMARY KEY,
    source VARCHAR(64) NOT NULL,
    slot BIGINT NULL,
    seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed BOOLEAN NOT NULL DEFAULT FALSE,
    processing_started_at TIMESTAMP NULL,
    attempts INT NOT NULL DEFAULT 0,
    error TEXT NULL,
    KEY idx_raw_signatures_processed (processed, seen_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_raw.raw_transactions (
    signature VARCHAR(128) PRIMARY KEY,
    slot BIGINT NULL,
    block_time DATETIME NULL,
    payload_json JSON NOT NULL,
    inserted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.wallets (
    wallet_address VARCHAR(128) PRIMARY KEY,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    score DECIMAL(18,6) NOT NULL DEFAULT 0,
    label VARCHAR(255) NULL,
    funder_wallet VARCHAR(128) NULL,
    funder_type VARCHAR(255) NULL,
    total_trades INT NOT NULL DEFAULT 0,
    fresh_token_buys INT NOT NULL DEFAULT 0,
    buy_count INT NOT NULL DEFAULT 0,
    sell_count INT NOT NULL DEFAULT 0,
    total_buy_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    total_sell_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    avg_buy_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    avg_sell_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    avg_trade_confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    realized_pnl_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    unrealized_cost_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    open_positions INT NOT NULL DEFAULT 0,
    win_like_sells INT NOT NULL DEFAULT 0,
    entity_type VARCHAR(128) NULL,
    entity_quality DECIMAL(18,6) NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.tokens (
    mint VARCHAR(128) PRIMARY KEY,
    symbol VARCHAR(64) NULL,
    name VARCHAR(255) NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    first_buy_at DATETIME NULL,
    first_sell_at DATETIME NULL,
    first_liquidity_at DATETIME NULL,
    first_source_program VARCHAR(128) NULL,
    venue VARCHAR(128) NULL,
    deployer_wallet VARCHAR(128) NULL,
    launch_stage VARCHAR(32) NOT NULL DEFAULT 'unknown',
    launch_confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    mention_count INT NOT NULL DEFAULT 0,
    buy_count INT NOT NULL DEFAULT 0,
    sell_count INT NOT NULL DEFAULT 0,
    unique_buyers INT NOT NULL DEFAULT 0,
    total_buy_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    total_sell_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.trades (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    signature VARCHAR(128) NOT NULL,
    wallet_address VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NOT NULL,
    symbol VARCHAR(64) NULL,
    side VARCHAR(16) NOT NULL,
    token_amount DECIMAL(30,10) NOT NULL DEFAULT 0,
    usd_value DECIMAL(30,10) NOT NULL DEFAULT 0,
    sol_value DECIMAL(30,10) NOT NULL DEFAULT 0,
    source_program VARCHAR(128) NULL,
    venue VARCHAR(128) NULL,
    trade_path TEXT NULL,
    route_hops INT NOT NULL DEFAULT 1,
    tx_type VARCHAR(64) NULL,
    confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    block_time DATETIME NULL,
    inserted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_trade_dedupe (signature, wallet_address, mint, side, token_amount, usd_value),
    KEY idx_trades_wallet_time (wallet_address, block_time),
    KEY idx_trades_mint_time (mint, block_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.trade_lots (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    wallet_address VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NOT NULL,
    symbol VARCHAR(64) NULL,
    buy_signature VARCHAR(128) NOT NULL,
    buy_time DATETIME NULL,
    initial_quantity DECIMAL(30,10) NOT NULL,
    remaining_quantity DECIMAL(30,10) NOT NULL,
    unit_cost_usd DECIMAL(30,10) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_trade_lots_wallet_mint (wallet_address, mint, buy_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.wallet_positions (
    wallet_address VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NOT NULL,
    symbol VARCHAR(64) NULL,
    quantity DECIMAL(30,10) NOT NULL DEFAULT 0,
    cost_basis_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    avg_cost_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    realized_pnl_usd DECIMAL(30,10) NOT NULL DEFAULT 0,
    first_buy_at DATETIME NULL,
    last_trade_at DATETIME NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (wallet_address, mint),
    KEY idx_wallet_positions_wallet (wallet_address)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.wallet_funders (
    wallet_address VARCHAR(128) PRIMARY KEY,
    funder_wallet VARCHAR(128) NULL,
    funder_label VARCHAR(255) NULL,
    inferred_from_signature VARCHAR(128) NULL,
    first_funded_at DATETIME NULL,
    confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    source VARCHAR(128) NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.address_entities (
    address VARCHAR(128) PRIMARY KEY,
    label VARCHAR(255) NULL,
    entity_type VARCHAR(128) NULL,
    confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    source VARCHAR(128) NULL,
    notes TEXT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.wallet_edges (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    wallet_a VARCHAR(128) NOT NULL,
    wallet_b VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NULL,
    mint_key VARCHAR(128) GENERATED ALWAYS AS (IFNULL(mint, '__NULL__')) STORED,
    edge_type VARCHAR(64) NOT NULL,
    edge_score DECIMAL(18,6) NOT NULL DEFAULT 0,
    meta_json JSON NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_wallet_edges (wallet_a, wallet_b, mint_key, edge_type),
    KEY idx_wallet_edges_a (wallet_a),
    KEY idx_wallet_edges_b (wallet_b)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.token_launch_signals (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    mint VARCHAR(128) NOT NULL,
    signal_type VARCHAR(64) NOT NULL,
    signal_value DECIMAL(30,10) NULL,
    source VARCHAR(128) NULL,
    signature VARCHAR(128) NULL,
    observed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_launch_signals_mint (mint, observed_at),
    KEY idx_launch_signals_mint_type_source (mint, signal_type, source, observed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.unknown_programs (
    program_id VARCHAR(128) PRIMARY KEY,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    seen_count INT NOT NULL DEFAULT 0,
    tx_count INT NOT NULL DEFAULT 0,
    buy_count INT NOT NULL DEFAULT 0,
    sell_count INT NOT NULL DEFAULT 0,
    routed_count INT NOT NULL DEFAULT 0,
    sample_signature VARCHAR(128) NULL,
    sample_source VARCHAR(128) NULL,
    promoted BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT NULL,
    KEY idx_unknown_programs_seen (last_seen_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.alerts_queue (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    signature VARCHAR(128) NOT NULL,
    wallet_address VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NOT NULL,
    symbol VARCHAR(64) NULL,
    side VARCHAR(16) NOT NULL,
    usd_value DECIMAL(30,10) NOT NULL DEFAULT 0,
    confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    wallet_score DECIMAL(18,6) NOT NULL DEFAULT 0,
    cluster_count INT NOT NULL DEFAULT 0,
    token_buy_velocity INT NOT NULL DEFAULT 0,
    token_unique_buyers INT NOT NULL DEFAULT 0,
    launch_stage VARCHAR(32) NULL,
    launch_confidence DECIMAL(18,6) NOT NULL DEFAULT 0,
    venue VARCHAR(128) NULL,
    priority DECIMAL(18,6) NOT NULL DEFAULT 0,
    reason TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent BOOLEAN NOT NULL DEFAULT FALSE,
    sent_at DATETIME NULL,
    UNIQUE KEY uq_alerts_queue (signature, wallet_address, mint, side),
    KEY idx_alerts_queue_sent (sent, created_at),
    KEY idx_alerts_queue_wallet (wallet_address, sent)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS solana_tracker_app.alerts_sent (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    dedupe_key VARCHAR(255) NOT NULL UNIQUE,
    signature VARCHAR(128) NOT NULL,
    wallet_address VARCHAR(128) NOT NULL,
    mint VARCHAR(128) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
