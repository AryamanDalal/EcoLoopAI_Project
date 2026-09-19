# Frequently Asked Questions (FAQ)

## General Questions

### What is the purpose of this application?

EcoLoop serves two purposes: it lets users generate drone-style imagery of whales with fine-tuned AI models, and it turns the ratings and uploads those users contribute into a dataset that helps scientists train computer vision models for whale detection in the wild.

### Do I need to create an account?

Yes. Generating images, rating them, uploading photos and training models all require an account. Registration asks for an email address, which must be verified through the emailed link before you can log in. Administrators can also invite users directly; an invited user sets a password from the invitation email and is verified at the same time. Accounts are meant for a small, curated research community rather than the general public.

## Image Generation

### Why does generation take time?

Every image is created from scratch by a diffusion model (FLUX.1 or SDXL, optionally with a LoRA adapter) running on a GPU at a hosting provider. A request typically takes 20 to 60 seconds, and the first request after a period of inactivity can take longer while the model is loaded onto a GPU.

### Can I download the images I create?

You can save any image you generate (right-click and choose "Save Image"). What you may do with it depends on the licence of the model that produced it: FLUX.1 [dev] is released under a non-commercial licence, and SDXL 1.0 under the CreativeML Open RAIL++-M licence. The [third-party notices](../../THIRD_PARTY_NOTICES.md) list the models and their licences; check them before using images outside personal, educational or research use.

### Why do some images look strange?

AI models are not perfect. The system may produce artifacts, anatomical errors or the wrong species. This is normal for current generative models. Giving such images a low rating helps: ratings are used to decide which images enter the research dataset and which models need improvement.

### Why was my upload or generated image flagged?

Every image is screened automatically by a CLIP model that compares it with a reference embedding of real whale photographs. Images that score below the threshold are kept but excluded from the rating queue. The check is conservative and can reject unusual but valid images; it is a first filter, not a final verdict.

## Data & Privacy

### How is my rating data used?

Ratings filter out low-quality images. Highly rated images are prioritized for the scientific dataset, which is used to train other AI models to recognise real whales in the ocean.

### Is my personal information shared?

No. Images you generate or upload may be shown to other logged-in users in the rating queue and included in the research dataset, but your account details (email address, password) are never shared. Passwords are stored only as bcrypt hashes.

### Can I delete my account?

There is no self-service deletion yet. Use the contact form (`/contact`) to ask the maintainers to remove your account and, if you wish, the images you uploaded.
