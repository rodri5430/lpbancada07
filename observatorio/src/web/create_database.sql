
CREATE DATABASE bancada7LP
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE bancada7LP;

CREATE TABLE dispositivo (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,

    application_id VARCHAR(100) NOT NULL,
    device_id VARCHAR(100) NOT NULL,
    dev_eui VARCHAR(32) NOT NULL DEFAULT '',

    criado_em DATETIME NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT dispositivo_unico
        UNIQUE (application_id, device_id)
);

CREATE TABLE tentativa (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,

    chave_evento VARCHAR(200) NOT NULL,

    dispositivo_id BIGINT NULL,

    received_at DATETIME NULL,
    ingested_at DATETIME NOT NULL,

    f_cnt INT NULL,

    origem VARCHAR(20) NOT NULL,
    modo_aquisicao VARCHAR(20) NOT NULL,
    estado VARCHAR(20) NOT NULL,

    motivos JSON NOT NULL,
    evento_sanitizado JSON NOT NULL,

    registado_em DATETIME NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT tentativa_dispositivo_fk
        FOREIGN KEY (dispositivo_id)
        REFERENCES dispositivo(id)
        ON DELETE RESTRICT,

    INDEX idx_tentativa_evento (chave_evento),
    INDEX idx_tentativa_dispositivo (dispositivo_id),
    INDEX idx_tentativa_data (received_at),

    CONSTRAINT tentativa_origem_chk
        CHECK (origem IN ('real', 'synthetic')),

    CONSTRAINT tentativa_modo_chk
        CHECK (modo_aquisicao IN ('live', 'replay')),

    CONSTRAINT tentativa_estado_chk
        CHECK (
            estado IN (
                'aceite',
                'duplicada',
                'sem_medicoes',
                'rejeitada'
            )
        )
);

CREATE TABLE observacao (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,

    dispositivo_id BIGINT NOT NULL,
    tentativa_id BIGINT NOT NULL,

    chave_evento VARCHAR(200) NOT NULL,
    grandeza VARCHAR(50) NOT NULL,

    valor DOUBLE NULL,
    unidade VARCHAR(20) NOT NULL,

    qualidade VARCHAR(10) NOT NULL,

    measured_at DATETIME NULL,
    received_at DATETIME NOT NULL,
    ingested_at DATETIME NOT NULL,

    origem VARCHAR(20) NOT NULL,
    modo_aquisicao VARCHAR(20) NOT NULL,

    chegada_atrasada BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT observacao_dispositivo_fk
        FOREIGN KEY (dispositivo_id)
        REFERENCES dispositivo(id)
        ON DELETE RESTRICT,

    CONSTRAINT observacao_tentativa_fk
        FOREIGN KEY (tentativa_id)
        REFERENCES tentativa(id)
        ON DELETE RESTRICT,

    CONSTRAINT observacao_unica_por_evento
        UNIQUE (chave_evento, grandeza),

    INDEX obs_disp_grand_tempo
        (dispositivo_id, grandeza, received_at),

    CONSTRAINT observacao_qualidade_chk
        CHECK (qualidade IN ('valid', 'missing')),

    CONSTRAINT observacao_origem_chk
        CHECK (origem IN ('real', 'synthetic')),

    CONSTRAINT observacao_modo_chk
        CHECK (modo_aquisicao IN ('live', 'replay'))
);

