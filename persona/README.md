# The persona folder — this is where you become the bot

Everything in this folder is just plain text (Markdown). You do **not** need
to touch any code to make this chatbot sound like you. You edit these files,
save them, and restart the app.

The files ship filled in with a **made-up example person named Alex Rivera**
so the app works the moment you download it. Your job is to replace Alex with
you.

## The files

| File | What goes in it |
|------|-----------------|
| `persona-system.md` | The most important one. Your name and the ground rules for how the bot behaves. **Start here.** |
| `bio.md` | Your background and life story. |
| `work.md` | What you do, your career, what you're good at. |
| `projects.md` | Things you've built, written, or organized. |
| `interests.md` | Hobbies and passions. What you do for fun. |
| `opinions.md` | What you actually think. Views and takes. |
| `style.md` | *How* you talk. Include real phrases you use. |
| `stories.md` | Little anecdotes, habits, and quirks. |
| `persona-tone.md` | Advanced: controls the tone sliders. You can ignore this to start. |

## How to edit

1. Open a file in any text editor (even Notepad or TextEdit works).
2. Delete the example text and write about yourself in the **first person**
   ("I grew up...", "I think...").
3. Save the file.
4. Restart the app so it picks up your changes.

The lines wrapped in `<!--` and `-->` are notes to you. The app ignores them,
and you can delete them once you've read them.

## Tips for a convincing persona

- **Write like you talk.** Short sentences, your real phrases, your actual
  opinions. This matters more than writing a lot.
- **Be specific.** "I love hiking" is forgettable. "I do the same 5-mile loop
  every Sunday and always stop at the same terrible coffee cart" is you.
- **Include real quotes** in `style.md`. The bot copies your voice from these.
- **Only include what you're happy to be public.** Anything you write here can
  be repeated to anyone who chats with the bot. Don't put in home addresses,
  phone numbers, private details about family, passwords, or anything you'd
  regret a stranger reading.
- **You don't have to fill in every file.** If you have no projects to list,
  leave `projects.md` short or delete its contents. The bot uses whatever is
  there.

## Want to change which files are used?

The list of files loaded into the bot lives in `backend/persona.py` (the
`FILE_ORDER` list). You can add your own files or remove ones you don't want.
That's the only place code needs to change if you rename or add files.
