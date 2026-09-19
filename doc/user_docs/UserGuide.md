# User Guide

## Introduction

EcoLoop lets you generate synthetic drone-style images of whales with fine-tuned AI models, rate the results, and contribute your own photographs. Ratings and uploads feed a research dataset used to train whale-detection computer vision models.

Everything except the home page, the contact form and the background-player demo requires an account.

## 1. Creating an Account

1. Open **Register** in the navigation bar (`/register`) and enter your email, a password (8 to 128 characters) and a display name.
2. Check your inbox for a verification email and click the link. It opens `/verify-email` and confirms your address; the link is valid for 48 hours.
3. Open **Login** (`/login`) and sign in. Until the email address is verified, login is refused with "Email not verified".

If an administrator invited you instead, the invitation email links to `/accept-invite`, where you choose a password. Accepting the invite verifies the address at the same time, so you can log in immediately afterwards.

Your session is stored in the browser and lasts 24 hours; after that you are sent back to the login page.

## 2. The Tool Hub

After logging in, open **Tool** in the navigation bar (`/tool/landing`). It shows three cards:

| Card | What it opens |
| --- | --- |
| **Generate** | The image generation tool (`/tool`). |
| **Upload** | The upload form for your own whale photos (`/tool/upload`). |
| **Rate** | The community rating gallery (`/tool/rating`). |

Model training is not a card; it is the **Train** link in the navigation bar (`/tool/train`).

## 3. Generating Whale Images

1. Choose a species from the picker. Six species are available, grouped into toothed (Orca, Beluga Whale, Sperm Whale) and baleen (Humpback Whale, Blue Whale, Gray Whale).
2. Optionally toggle preset tags (view, context and behavior, such as *top-down*, *underwater* or *breaching*) and pick a LoRA model from the model selector. With no model selected the built-in default model is used.
3. Type a short description in the prompt box and submit it.
4. The generated image appears in the conversation view when it is ready. Generation typically takes 20 to 60 seconds; the first request after a period of inactivity can take longer while the model warms up on the hosting provider.

Each generated image is automatically screened by a CLIP-based whale detector before it enters the rating queue. Images that fail the screen are kept but not shown to raters.

## 4. Rating Images

1. Open the **Rate** card (`/tool/rating`).
2. Use the species chips to filter the queue, or leave them all unselected to see every species.
3. Click the star that best describes the image, from 1 (poor) to 5 (excellent). The rating is saved immediately; you can change it later by clicking a different star.

High-rated images are prioritized for the research dataset, and low ratings signal that a model needs improvement.

## 5. Uploading Your Own Images

1. Open the **Upload** card (`/tool/upload`).
2. Select the species, confirm the consent statement, add optional notes and choose one JPEG or PNG file. Uploads are limited to 10 MB.
3. Submit. The result banner reports whether the image was accepted, flagged for review or left pending review by the automatic whale check, together with its similarity score when available.

Only upload images you have the right to share for research use.

## 6. Training Custom Models

The **Train** page (`/tool/train`) has four tabs:

- **Import from HuggingFace** — paste a HuggingFace model repository id (`user/model-name`) or URL, click **Validate**, then **Import Model**. The repository must contain LoRA weights (`.safetensors`); no training runs.
- **Train New Model** — give the model a name and trigger word, pick the base model type (Flux or SDXL), and add 10 to 20 training images (JPG, PNG or WebP) with a caption for each. Captions can be typed per image or supplied as a single CSV file. The estimated cost shown on the form is charged to the project's Replicate account.
- **Retrain Model** — start a new version of a model you trained earlier, combining its original images with new ones. The combined dataset must still contain 10 to 20 images.
- **My Jobs** — a live list of your jobs. Progress updates stream in automatically; running jobs can be cancelled here.

Training runs on Replicate; how long it takes depends on the base model and the provider's queue (the Flux trainer is the faster of the two). Once a job succeeds the model appears in the generation tool's model selector.

## 7. Your Profile

Open **Profile** (`/profile`) to view or edit your display name, username, organization and bio.

## Common Terms

- **Prompt**: the text description sent to the AI model to create an image.
- **LoRA**: a small adapter trained on top of a base image model (Flux or SDXL) that teaches it a specific subject, such as one whale species.
- **Trigger word**: a token you choose when training a LoRA; including it in a prompt activates the adapter's learned subject.
- **Generation time**: how long an image takes to produce, usually 20 to 60 seconds.
- **CLIP check**: the automatic screen that compares each image with a reference embedding of real whale photographs before humans rate it.
