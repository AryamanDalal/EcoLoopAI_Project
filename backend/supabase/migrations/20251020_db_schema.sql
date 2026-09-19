-- DB pre migrations

-- USER MANAGEMENT

-- User roles enum
CREATE TYPE user_role AS ENUM ('anonymous', 'authenticated', 'admin', 'researcher');

-- User accounts table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    anonymous_identifier VARCHAR(255) UNIQUE, -- anonymous users without account
    username VARCHAR(100) UNIQUE,
    email VARCHAR(255) UNIQUE,
    role user_role NOT NULL DEFAULT 'anonymous',
    
    -- Optional profile fields
    organization VARCHAR(255),
    bio TEXT,
    
    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    last_login TIMESTAMP WITH TIME ZONE,
    account_migrated_from UUID REFERENCES users(id), -- track anonymous, authenticated migration
    
    CONSTRAINT username_required_for_authenticated CHECK (
        (role = 'anonymous') OR (username IS NOT NULL AND email IS NOT NULL)
    )
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_anonymous_identifier ON users(anonymous_identifier);
CREATE INDEX idx_users_role ON users(role);

-- ============================================
-- WHALE SPECIES MANAGEMENT
-- ============================================

CREATE TABLE whale_species (
    id SERIAL PRIMARY KEY,
    scientific_name VARCHAR(255) NOT NULL UNIQUE,
    common_name VARCHAR(255) NOT NULL,
    
    family VARCHAR(100),
    genus VARCHAR(100),
    
    description TEXT,
    characteristics JSONB, -- Flexible storage for species-specific traits
    
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_whale_species_scientific_name ON whale_species(scientific_name);
CREATE INDEX idx_whale_species_common_name ON whale_species(common_name);

-- ============================================
-- IMAGE MANAGEMENT - BASE TABLE
-- ============================================

-- Image status tracking
CREATE TYPE image_status AS ENUM (
    'pending_clip',      -- Waiting for CLIP
    'clip_passed',       -- Passed CLIP, ready for human rating
    'clip_failed',       -- Failed CLIP
    'in_rating',         -- being rated by humans
    'approved',          -- Approved for training dataset
    'rejected'           -- Rejected (admin override or failed criteria)
);

-- Base image table (polymorphic base for uploaded and generated images)
CREATE TABLE images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    image_type VARCHAR(20) NOT NULL CHECK (image_type IN ('uploaded', 'generated')),
    
    -- Storage
    file_path VARCHAR(500) NOT NULL, -- S3/object storage path
    file_size_bytes BIGINT,
    file_format VARCHAR(10), -- jpg, png, etc.
    width INTEGER,
    height INTEGER,
    
    -- Ownership
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Species association
    species_id INTEGER REFERENCES whale_species(id),
    
    -- Status and scoring
    status image_status NOT NULL DEFAULT 'pending_clip',
    clip_score DECIMAL(5,4),
    clip_model_version VARCHAR(50),
    clip_scored_at TIMESTAMP WITH TIME ZONE,
    
    -- Ratings (aggregated)
    average_human_rating DECIMAL(3,2),
    total_ratings INTEGER DEFAULT 0,
    composite_score DECIMAL(5,4), -- combined human and clip
    
    -- Training dataset tracking
    approved_for_training BOOLEAN DEFAULT FALSE,
    approved_by UUID REFERENCES users(id),
    approved_at TIMESTAMP WITH TIME ZONE,
    
    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    -- Soft delete for audit trail
    deleted_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_images_user_id ON images(user_id);
CREATE INDEX idx_images_type ON images(image_type);
CREATE INDEX idx_images_status ON images(status);
CREATE INDEX idx_images_species_id ON images(species_id);
CREATE INDEX idx_images_clip_score ON images(clip_score) WHERE clip_score IS NOT NULL;
CREATE INDEX idx_images_approved_for_training ON images(approved_for_training) WHERE approved_for_training = TRUE;
CREATE INDEX idx_images_created_at ON images(created_at);

-- ============================================
-- UPLOADED IMAGES
-- ============================================

CREATE TABLE uploaded_images (
    image_id UUID PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
    
    -- metadata (optional fields from upload)
    original_filename VARCHAR(255),
    capture_timestamp TIMESTAMP WITH TIME ZONE,
    capture_location_lat DECIMAL(10,8),
    capture_location_lon DECIMAL(11,8),
    equipment_used VARCHAR(255),
    
    -- metadata as JSON
    extra_metadata JSONB,
    
    -- Upload batch tracking
    upload_batch_id UUID, -- images uploaded together
    
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_uploaded_images_batch ON uploaded_images(upload_batch_id);
CREATE INDEX idx_uploaded_images_capture_timestamp ON uploaded_images(capture_timestamp);
CREATE INDEX idx_uploaded_images_location ON uploaded_images(capture_location_lat, capture_location_lon);

-- ============================================
-- GENERATED IMAGES
-- ============================================

CREATE TABLE generated_images (
    image_id UUID PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
    
    -- generation parameters
    generation_batch_id UUID NOT NULL, -- Links images from same generation click
    prompt_id UUID NOT NULL, -- References the prompt used
    
    -- model information
    model_checkpoint_id INTEGER, -- Which model version generated this
    seed BIGINT,
    inference_steps INTEGER,
    guidance_scale DECIMAL(5,2),
    
    -- maybe image for img2img (future feature)
    -- source_image_id UUID REFERENCES images(id),
    
    -- generation metadata
    generation_parameters JSONB, -- Flexible storage for other params
    
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_generated_images_batch ON generated_images(generation_batch_id);
CREATE INDEX idx_generated_images_prompt ON generated_images(prompt_id);
CREATE INDEX idx_generated_images_model ON generated_images(model_checkpoint_id);

-- ============================================
-- PROMPT & TAG MANAGEMENT
-- ============================================

-- tags for structured prompts
CREATE TABLE tags (
    id SERIAL PRIMARY KEY,
    category VARCHAR(100) NOT NULL, -- e.g., 'behavior', 'environment', 'quality'
    tag_name VARCHAR(100) NOT NULL,
    description TEXT,
    
    -- Access control
    admin_only BOOLEAN DEFAULT FALSE,
    
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    UNIQUE(category, tag_name)
);

CREATE INDEX idx_tags_category ON tags(category);
CREATE INDEX idx_tags_admin_only ON tags(admin_only);

-- prompts used for generation
CREATE TABLE prompts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- prompt type
    is_freeform BOOLEAN DEFAULT FALSE, -- TRUE for admin/high-privilege users
    
    -- Structured prompt (for regular users)
    selected_tags INTEGER[], -- Array of tag IDs
    
    -- Freeform prompt (for admin users)
    freeform_text TEXT,
    
    final_prompt TEXT NOT NULL, -- The actual prompt sent to the model
    
    -- Species target
    species_id INTEGER REFERENCES whale_species(id),
    
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_prompts_user_id ON prompts(user_id);
CREATE INDEX idx_prompts_species_id ON prompts(species_id);
CREATE INDEX idx_prompts_created_at ON prompts(created_at);

-- ============================================
-- RATING SYSTEM
-- ============================================

CREATE TABLE ratings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    image_id UUID NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- Rating value
    rating_value INTEGER NOT NULL CHECK (rating_value >= 1 AND rating_value <= 5),
    
    -- feedback
    comment TEXT,
    
    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    -- Prevent duplicate ratings
    UNIQUE(image_id, user_id)
);

CREATE INDEX idx_ratings_image_id ON ratings(image_id);
CREATE INDEX idx_ratings_user_id ON ratings(user_id);
CREATE INDEX idx_ratings_value ON ratings(rating_value);
CREATE INDEX idx_ratings_created_at ON ratings(created_at);

-- ============================================
-- MODEL MANAGEMENT
-- ============================================

-- Fine-tuned model checkpoints
CREATE TABLE model_checkpoints (
    id SERIAL PRIMARY KEY,
    
    -- Model identification
    model_name VARCHAR(255) NOT NULL,
    version VARCHAR(50) NOT NULL,
    checkpoint_path VARCHAR(500) NOT NULL, -- storage path
    
    -- Species-specific model
    species_id INTEGER REFERENCES whale_species(id),
    
    -- Model lineage
    parent_checkpoint_id INTEGER REFERENCES model_checkpoints(id),
    
    -- Training information
    training_dataset_id INTEGER, -- References training_datasets table
    
    -- Performance metrics
    metrics JSONB, -- CLIP score, etc.
    
    -- Status
    is_active BOOLEAN DEFAULT FALSE, -- Currently used for generation
    
    -- Metadata
    notes TEXT,
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    UNIQUE(model_name, version)
);

CREATE INDEX idx_model_checkpoints_species ON model_checkpoints(species_id);
CREATE INDEX idx_model_checkpoints_active ON model_checkpoints(is_active) WHERE is_active = TRUE;
CREATE INDEX idx_model_checkpoints_created_at ON model_checkpoints(created_at);

-- ============================================
-- TRAINING DATASET MANAGEMENT
-- ============================================

-- Training dataset batches
CREATE TABLE training_datasets (
    id SERIAL PRIMARY KEY,
    
    -- Dataset identification
    dataset_name VARCHAR(255) NOT NULL,
    version VARCHAR(50) NOT NULL,
    
    -- Description
    description TEXT,
    species_id INTEGER REFERENCES whale_species(id),
    
    -- Statistics
    total_images INTEGER NOT NULL DEFAULT 0,
    total_uploaded_images INTEGER NOT NULL DEFAULT 0,
    total_generated_images INTEGER NOT NULL DEFAULT 0,
    
    -- quality used
    min_clip_score DECIMAL(5,4),
    min_human_rating DECIMAL(3,2),
    min_total_ratings INTEGER,
    
    -- Status
    is_finalized BOOLEAN DEFAULT FALSE,
    finalized_at TIMESTAMP WITH TIME ZONE,
    
    -- Metadata
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    UNIQUE(dataset_name, version)
);

CREATE INDEX idx_training_datasets_species ON training_datasets(species_id);
CREATE INDEX idx_training_datasets_finalized ON training_datasets(is_finalized);

-- Images in training datasets
CREATE TABLE training_dataset_images (
    id SERIAL PRIMARY KEY,
    dataset_id INTEGER NOT NULL REFERENCES training_datasets(id) ON DELETE CASCADE,
    image_id UUID NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    
    -- Snapshot of image quality at inclusion time
    clip_score_at_inclusion DECIMAL(5,4),
    human_rating_at_inclusion DECIMAL(3,2),
    total_ratings_at_inclusion INTEGER,
    
    added_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    
    UNIQUE(dataset_id, image_id)
);

CREATE INDEX idx_training_dataset_images_dataset ON training_dataset_images(dataset_id);
CREATE INDEX idx_training_dataset_images_image ON training_dataset_images(image_id);

-- ============================================
-- AUDIT & ACTIVITY LOG
-- ============================================

CREATE TYPE activity_type AS ENUM (
    'user_created',
    'user_migrated',
    'image_uploaded',
    'image_generated',
    'image_clip_scored',
    'image_rated',
    'image_approved',
    'image_rejected',
    'dataset_created',
    'model_trained'
);

CREATE TABLE activity_log (
    id BIGSERIAL PRIMARY KEY,
    
    -- Activity details
    activity_type activity_type NOT NULL,
    user_id UUID REFERENCES users(id),
    
    -- Related entities
    image_id UUID REFERENCES images(id),
    dataset_id INTEGER REFERENCES training_datasets(id),
    model_checkpoint_id INTEGER REFERENCES model_checkpoints(id),
    
    -- Additional context
    details JSONB,
    
    -- Metadata
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_activity_log_user_id ON activity_log(user_id);
CREATE INDEX idx_activity_log_type ON activity_log(activity_type);
CREATE INDEX idx_activity_log_created_at ON activity_log(created_at);
CREATE INDEX idx_activity_log_image_id ON activity_log(image_id) WHERE image_id IS NOT NULL;

-- ============================================
-- TRIGGERS FOR AUTOMATIC UPDATES
-- ============================================

-- Update updated_at timestamp
CREATE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_images_updated_at BEFORE UPDATE ON images
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_ratings_updated_at BEFORE UPDATE ON ratings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Recalculate average rating when new rating is added
CREATE FUNCTION recalculate_image_rating()
RETURNS TRIGGER AS $$
BEGIN
    UPDATE images
    SET 
        average_human_rating = (
            SELECT AVG(rating_value)::DECIMAL(3,2)
            FROM ratings
            WHERE image_id = NEW.image_id
        ),
        total_ratings = (
            SELECT COUNT(*)
            FROM ratings
            WHERE image_id = NEW.image_id
        ),
        updated_at = NOW()
    WHERE id = NEW.image_id;
    
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_image_rating_after_new_rating
    AFTER INSERT OR UPDATE ON ratings
    FOR EACH ROW EXECUTE FUNCTION recalculate_image_rating();

-- *********************************************** 
-- Addtional Views etc. might need to be added later. This is v1 of the DB schema.
--