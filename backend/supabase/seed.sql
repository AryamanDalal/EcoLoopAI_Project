-- Development seed data for the EcoLoop database (species, dev user, tags).
-- Applied automatically after the migrations by `supabase db reset`
-- (see [db.seed] in config.toml). The schema itself lives in
-- supabase/migrations/; nothing here creates tables.
--
-- LOCAL DEVELOPMENT ONLY: never apply this file to a hosted project. It
-- creates a verified, approved login with a publicly known password.

-- ============================================
-- Seed Whale Species
-- ============================================

INSERT INTO whale_species (scientific_name, common_name, family, genus, description, characteristics) VALUES
(
    'Megaptera novaeangliae',
    'Humpback Whale',
    'Balaenopteridae',
    'Megaptera',
    'The humpback whale is a species of baleen whale known for its distinctive body shape, long pectoral fins, and complex vocalizations.',
    '{
        "average_length": "12-16 meters",
        "average_weight": "25-30 metric tons",
        "distinctive_features": ["Long pectoral fins", "Knobby head", "Black and white coloration"],
        "habitat": "Worldwide oceans",
        "conservation_status": "Least Concern",
        "diet": "Krill, small fish",
        "lifespan": "45-50 years"
    }'::jsonb
),
(
    'Balaenoptera musculus',
    'Blue Whale',
    'Balaenopteridae',
    'Balaenoptera',
    'The blue whale is the largest animal ever known to have lived on Earth, reaching lengths of up to 30 meters.',
    '{
        "average_length": "24-27 meters",
        "average_weight": "100-120 metric tons",
        "distinctive_features": ["Massive size", "Blue-gray coloration", "Mottled pattern"],
        "habitat": "All major oceans",
        "conservation_status": "Endangered",
        "diet": "Primarily krill",
        "lifespan": "80-90 years"
    }'::jsonb
),
(
    'Orcinus orca',
    'Orca',
    'Delphinidae',
    'Orcinus',
    'The orca, or killer whale, is a toothed whale and the largest member of the dolphin family. Highly intelligent and social.',
    '{
        "average_length": "6-8 meters",
        "average_weight": "3-5 metric tons",
        "distinctive_features": ["Black and white coloration", "Tall dorsal fin", "White eye patches"],
        "habitat": "All oceans, most common in coastal areas",
        "conservation_status": "Data Deficient",
        "diet": "Fish, marine mammals, sea birds",
        "lifespan": "50-80 years"
    }'::jsonb
),
(
    'Delphinapterus leucas',
    'Beluga Whale',
    'Monodontidae',
    'Delphinapterus',
    'The beluga whale is a small, white whale known for its distinctive color and bulbous forehead called a melon.',
    '{
        "average_length": "4-5 meters",
        "average_weight": "1-1.5 metric tons",
        "distinctive_features": ["All-white coloration", "No dorsal fin", "Bulbous forehead"],
        "habitat": "Arctic and sub-Arctic waters",
        "conservation_status": "Near Threatened",
        "diet": "Fish, crustaceans, mollusks",
        "lifespan": "35-50 years"
    }'::jsonb
),
(
    'Eschrichtius robustus',
    'Gray Whale',
    'Eschrichtiidae',
    'Eschrichtius',
    'The gray whale is a baleen whale known for one of the longest migrations of any mammal, traveling up to 12,000 miles round trip.',
    '{
        "average_length": "11-15 meters",
        "average_weight": "15-33 metric tons",
        "distinctive_features": ["Gray coloration with white patches", "No dorsal fin", "Barnacle-covered skin"],
        "habitat": "North Pacific Ocean",
        "conservation_status": "Least Concern",
        "diet": "Bottom-dwelling amphipods",
        "lifespan": "55-70 years"
    }'::jsonb
),
(
    'Physeter macrocephalus',
    'Sperm Whale',
    'Physeteridae',
    'Physeter',
    'The sperm whale is the largest toothed whale and has the largest brain of any animal. Known for deep diving abilities.',
    '{
        "average_length": "16-20 meters",
        "average_weight": "35-45 metric tons",
        "distinctive_features": ["Massive square head", "Dark gray coloration", "Wrinkled skin"],
        "habitat": "Deep waters worldwide",
        "conservation_status": "Vulnerable",
        "diet": "Primarily giant squid",
        "lifespan": "60-70 years"
    }'::jsonb
);

-- ============================================
-- Seed Default User (for development)
-- ============================================
-- Local development only: this account (dev@ecoloop.local) is verified and
-- approved with the public placeholder password below. Its id matches
-- DEFAULT_USER_ID in app/api/dependencies.py, which the dev auth bypass uses.

-- The users table (public.users) no longer has an email column and its
-- id is a foreign key into auth_users(id) (see
-- supabase/migrations/20251102_refactor_users_to_auth_fk.sql), so the auth
-- identity must be created first, then the public.users profile row.
-- The password hash below is for the placeholder password
-- "local-dev-only-changeme" -- change it if you actually need to log in
-- as this seeded user locally.
INSERT INTO auth_users (id, email, password_hash, display_name, username, role, email_status, admin_approval) VALUES
(
    '155f77ff-b1f2-40d4-9b7d-d37884f04b8d',
    'dev@ecoloop.local',
    '$2b$12$VSnX.TS39GEmdWm0LJbJtussjvxGubXay7fz.xvCl8ejV4mStrv1y',
    'Dev User',
    'dev_user',
    'researcher',
    'verified',
    'approved'
) ON CONFLICT (id) DO NOTHING;

INSERT INTO users (id, username, role, organization, bio) VALUES
(
    '155f77ff-b1f2-40d4-9b7d-d37884f04b8d',
    'dev_user',
    'researcher',
    'EcoLoop Development',
    'Default development user for testing'
) ON CONFLICT (id) DO NOTHING;

-- ============================================
-- Seed Tags for Structured Prompts
-- ============================================

INSERT INTO tags (category, tag_name, description, admin_only) VALUES
-- Behavior tags
('behavior', 'breaching', 'Whale jumping out of water', false),
('behavior', 'tail_slapping', 'Whale slapping tail on water surface', false),
('behavior', 'spy_hopping', 'Whale vertically rising to look above surface', false),
('behavior', 'feeding', 'Whale actively feeding', false),
('behavior', 'swimming', 'Whale swimming normally', false),

-- Environment tags
('environment', 'ocean_surface', 'At or near the ocean surface', false),
('environment', 'underwater', 'Below the surface', false),
('environment', 'deep_water', 'In deep ocean waters', false),
('environment', 'coastal', 'Near coastline', false),
('environment', 'arctic', 'In arctic or icy waters', false),

-- Lighting/Quality tags
('quality', 'golden_hour', 'During sunrise or sunset', false),
('quality', 'aerial_view', 'View from above (drone/aircraft)', false),
('quality', 'close_up', 'Close-up detailed shot', false),
('quality', 'wide_angle', 'Wide landscape shot', false),
('quality', 'high_quality', 'High resolution and quality', false),

-- Weather tags
('weather', 'calm_water', 'Calm, smooth water surface', false),
('weather', 'rough_seas', 'Choppy or rough water', false),
('weather', 'sunny', 'Clear sunny day', false),
('weather', 'overcast', 'Cloudy or overcast sky', false),

-- Group behavior
('social', 'solo', 'Single whale', false),
('social', 'pod', 'Group of whales', false),
('social', 'mother_calf', 'Mother with calf', false);

-- ============================================
-- Storage bucket
-- ============================================

-- The app creates the public "Images" bucket on startup
-- (SupabaseStorageService.ensure_bucket_ready). It must be public because
-- image URLs are served straight to the browser.

-- ============================================
-- Row Level Security
-- ============================================

-- RLS is enabled on every public table by
-- migrations/20260919_enable_rls_all_tables.sql, with no anon/authenticated
-- policies: the backend talks to the database with the service role (which
-- bypasses RLS) and enforces authorization in the API layer itself.

-- ============================================
-- Verification Queries
-- ============================================

-- Count seeded data
-- SELECT 'whale_species', COUNT(*) FROM whale_species
-- UNION ALL
-- SELECT 'tags', COUNT(*) FROM tags
-- UNION ALL
-- SELECT 'users', COUNT(*) FROM users;
