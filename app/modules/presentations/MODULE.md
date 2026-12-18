Requires: auth
Single page at /presentations. A visitor uploads photos of a lesson from a student or teacher book and a .pptx template, and gets a new deck built on the template's layouts, fonts, and colors.
An OpenAI-compatible chat API reads the photos and writes the slide text. The prompt forbids tasks, examples, or answers that are not in the photos, and refuses anything other than lesson presentations.
Limits count saved presentations: 3 per anonymous visitor (an httpOnly cookie, stored hashed) and 10 per signed-in user. Refusals and failures do not count.
Generated files are stored in the `presentations` table. Uploaded photos and templates are not kept.
Set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in .env. The default model is for the Gemini free tier.
Follow-ups not built: slide pictures from the book, editing slides, per-IP limits, deleting old presentations.
