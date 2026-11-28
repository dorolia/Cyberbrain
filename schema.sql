-- 1. Create and select the database
CREATE DATABASE AiMemory;
GO
USE AiMemory;
GO

-- ==========================================
-- BASE TABLES (no foreign key dependencies)
-- ==========================================

CREATE TABLE categories (
    id INT IDENTITY(1,1) PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);

CREATE TABLE tags (
    id INT IDENTITY(1,1) PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);

CREATE TABLE core_facts (
    id INT IDENTITY(1,1) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    type VARCHAR(100),
    description VARCHAR(MAX),
    last_updated_at DATETIME DEFAULT GETDATE(),
    valid_until DATETIME
);

-- ==========================================
-- MAIN TABLES AND LINKED TABLES
-- ==========================================

CREATE TABLE memories (
    id INT IDENTITY(1,1) PRIMARY KEY,
    category_id INT,
    subject VARCHAR(255),
    content VARCHAR(MAX),
    priority INT,
    confidence INT,
    unusualness_score INT,
    source VARCHAR(50), 
    status VARCHAR(50),
    user_apparent_state VARCHAR(255),
    interaction_archetype VARCHAR(50),
    created_at DATETIME DEFAULT GETDATE(),
    created_by_instance VARCHAR(255),
    last_updated_at DATETIME,
    isDeleted TINYINT DEFAULT 0,
    deleted_at DATETIME,
    
    -- Foreign key to categories
    CONSTRAINT FK_memories_categories FOREIGN KEY (category_id) REFERENCES categories(id),
    
    -- ENUM emulation in MS SQL (change these to your own values!)
    CONSTRAINT CHK_memories_source CHECK (source IN ('user', 'system', 'api_extension')),
    CONSTRAINT CHK_memories_status CHECK (status IN ('active', 'archived', 'pending')),
    CONSTRAINT CHK_memories_archetype CHECK (interaction_archetype IN ('chat', 'command', 'observation'))
);

CREATE TABLE arcs (
    id INT IDENTITY(1,1) PRIMARY KEY,
    memory_id INT,  
    title VARCHAR(255),
    status VARCHAR(100),
    description VARCHAR(MAX),
    progress VARCHAR(MAX),
    opened_at DATETIME,
    closed_at DATETIME,
    created_by_instance VARCHAR(255),
    last_updated_at DATETIME,
    
    CONSTRAINT FK_arcs_memories FOREIGN KEY (memory_id) REFERENCES memories(id)
);

CREATE TABLE glossary (
    id INT IDENTITY(1,1) PRIMARY KEY,
    memory_id INT,
    term VARCHAR(255) NOT NULL,
    meaning VARCHAR(MAX),
    origin VARCHAR(MAX),
    created_at DATETIME DEFAULT GETDATE(),
    last_updated_at DATETIME,
    
    CONSTRAINT FK_glossary_memories FOREIGN KEY (memory_id) REFERENCES memories(id)
);

-- ==========================================
-- JUNCTION TABLES (N:M relationships)
-- ==========================================

CREATE TABLE tags2memory (
    memory_id INT,
    tag_id INT,
    
    -- Composite primary key
    CONSTRAINT PK_tags2memory PRIMARY KEY (memory_id, tag_id),
    CONSTRAINT FK_tags2memory_memories FOREIGN KEY (memory_id) REFERENCES memories(id),
    CONSTRAINT FK_tags2memory_tags FOREIGN KEY (tag_id) REFERENCES tags(id)
);

CREATE TABLE memory2arcs (
    arc_id INT,
    memory_id INT,
    
    CONSTRAINT PK_memory2arcs PRIMARY KEY (arc_id, memory_id),
    CONSTRAINT FK_memory2arcs_arcs FOREIGN KEY (arc_id) REFERENCES arcs(id),
    CONSTRAINT FK_memory2arcs_memories FOREIGN KEY (memory_id) REFERENCES memories(id)
);

CREATE TABLE memory2glossary (
    glossary_id INT,
    memory_id INT,
    
    CONSTRAINT PK_memory2glossary PRIMARY KEY (glossary_id, memory_id),
    CONSTRAINT FK_memory2glossary_glossary FOREIGN KEY (glossary_id) REFERENCES glossary(id),
    CONSTRAINT FK_memory2glossary_memories FOREIGN KEY (memory_id) REFERENCES memories(id)
);

CREATE TABLE core_facts2memory (
    memory_id INT,
    core_facts_id INT,
    
    CONSTRAINT PK_core_facts2memory PRIMARY KEY (memory_id, core_facts_id),
    CONSTRAINT FK_core_facts2memory_memories FOREIGN KEY (memory_id) REFERENCES memories(id),
    CONSTRAINT FK_core_facts2memory_core_facts FOREIGN KEY (core_facts_id) REFERENCES core_facts(id)
);

-- ==========================================
-- SELF-REFERENCING AND OTHER RELATIONSHIPS
-- ==========================================

CREATE TABLE core_facts_relationships (
    id INT IDENTITY(1,1) PRIMARY KEY,
    source_core_facts_id INT,
    target_core_facts_id INT,
    relation_type VARCHAR(255),
    created_at DATETIME DEFAULT GETDATE(),
    
    CONSTRAINT FK_cfr_source FOREIGN KEY (source_core_facts_id) REFERENCES core_facts(id),
    CONSTRAINT FK_cfr_target FOREIGN KEY (target_core_facts_id) REFERENCES core_facts(id)
);

CREATE TABLE media (
    id INT IDENTITY(1,1) PRIMARY KEY,
    file_path VARCHAR(512) NOT NULL,
    description VARCHAR(512),
    memory_id INT NULL,
    core_facts_id INT NULL,
    
    CONSTRAINT FK_media_memories FOREIGN KEY (memory_id) REFERENCES memories(id),
    CONSTRAINT FK_media_core_facts FOREIGN KEY (core_facts_id) REFERENCES core_facts(id)
);

CREATE TABLE memory_relationships (
    id INT IDENTITY(1,1) PRIMARY KEY,
    source_memory_id INT,
    target_memory_id INT,
    relation_type VARCHAR(255),
    created_at DATETIME DEFAULT GETDATE(),
    
    CONSTRAINT FK_mr_source FOREIGN KEY (source_memory_id) REFERENCES memories(id),
    CONSTRAINT FK_mr_target FOREIGN KEY (target_memory_id) REFERENCES memories(id)
);
GO