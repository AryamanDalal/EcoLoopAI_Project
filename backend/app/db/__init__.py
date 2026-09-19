"""Data-access layer.

Two stacks share one Postgres database (the local or hosted Supabase project):

* `repositories/` holds abstract interfaces and `supabase/` the PostgREST-backed
  implementations used for every domain table (images, prompts, ratings, LoRA
  models, training jobs, ...). They talk to the database through the Supabase
  client in `session.py`, authenticated with the service-role key.
* `public.auth_users` is the one exception: it is accessed through
  SQLAlchemy/psycopg (`database.py`, `models.py`, `seed.py`) because the auth
  flow wants transactional row access rather than the REST API.

Thin insert-only repos (training_images, contact_messages) skip the ABC. The
schema is owned by the SQL migrations in backend/supabase/migrations/.
"""
