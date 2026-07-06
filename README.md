# virtualme — your own digital persona chatbot

Make a chatbot that talks like *you*. People visit a web page, ask questions,
and get answers in your voice, based on information you write about yourself.

It looks like a normal chat app. Behind the scenes it uses Claude (an AI model
from Anthropic) plus a set of simple text files that describe who you are.

This project ships with a **made-up example person named Alex Rivera**, so it
works the moment you set it up. Then you replace Alex with you by editing some
text files. **No programming required to make it yours.**

---

## What you'll need

1. **A computer** (Mac, Windows, or Linux).
2. **An Anthropic API key** — this is what lets the bot talk to Claude. You get
   one at [console.anthropic.com](https://console.anthropic.com/). It looks like
   `sk-ant-...`. Using it costs a small amount of money per conversation (usually
   a fraction of a cent), billed by Anthropic.
3. **Two free tools installed:** Python and Node.js. See the next section.

> **Never share your API key or put it on the internet.** Treat it like a
> password. This project is set up to keep it private for you.

---

## Step 1: Install Python and Node.js

You only do this once.

- **Python 3.9 or newer** (3.12 is a good choice) — download from
  [python.org/downloads](https://www.python.org/downloads/). On Windows, during
  install, tick the box that says **"Add Python to PATH."**
  (Macs already come with a suitable Python, so you may be able to skip this.)
- **Node.js 18 or newer** — download the "LTS" version from
  [nodejs.org](https://nodejs.org/).

To check they installed, open a **terminal** (on Mac: the "Terminal" app; on
Windows: "PowerShell") and type these, pressing Enter after each:

```
python3 --version
node --version
```

If each prints a version number, you're good. (On Windows you may need to type
`python` instead of `python3`.)

---

## Step 2: Get this project onto your computer

Download this project (on GitHub, the green **Code** button → **Download ZIP**),
then unzip it. Or, if you know git:

```
git clone <this-repository-url>
```

Open a terminal and move into the project folder:

```
cd virtualme
```

(Everything below assumes you're inside the `virtualme` folder.)

---

## Step 3: Add your API key

The backend needs your Anthropic API key. Copy the example settings file and add
your key to it:

```
cp backend/.env.example backend/.env
```

(On Windows PowerShell use `copy backend\.env.example backend\.env`.)

Now open the new file `backend/.env` in any text editor and find this line:

```
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

Replace `sk-ant-your-key-here` with your actual key, then save the file. That's
the only setting you need to change to get started.

---

## Step 4: Start it

Run this one command:

```
./run.sh
```

(On Windows, see **"Running on Windows"** near the bottom.)

The first time, it installs a few things automatically — this can take a couple
of minutes. When it's ready, you'll see a message telling you to open your
browser at:

```
http://localhost:5173
```

Go there, and you'll be chatting with the example persona, Alex Rivera. 🎉

To stop the app, go back to the terminal and press **Ctrl + C**.

---

## Step 5: Make it *you*

This is the fun part, and it needs zero coding.

Open the **`persona`** folder. Inside are several text files:

| File | What to write in it |
|------|---------------------|
| `persona-system.md` | **Start here.** Put your name and the basic rules. |
| `bio.md` | Your background and life story. |
| `work.md` | What you do, your job, your career. |
| `projects.md` | Things you've made, written, or organized. |
| `interests.md` | Hobbies and passions. |
| `opinions.md` | What you actually think about things. |
| `style.md` | *How* you talk — include real phrases you use. |
| `stories.md` | Little anecdotes, habits, and quirks. |

Open each one in a text editor, delete the example text about Alex, and write
about **yourself** instead (in the first person: "I grew up...", "I think...").
Save each file.

There's a friendly guide with tips inside `persona/README.md`.

Then set the name shown in the app. Copy the frontend settings file:

```
cp frontend/.env.example frontend/.env
```

Open `frontend/.env` and change `VITE_PERSONA_NAME=Alex Rivera` to your name.

Finally, stop the app (Ctrl + C) and run `./run.sh` again to see your changes.

> **Golden rule:** anything you write in the persona files can be repeated to
> anyone who chats with the bot. Only include things you're happy to be public.
> Don't put in home addresses, phone numbers, passwords, or private details
> about other people.

---

## Frequently asked questions

**Does this cost money?**
The app is free. Talking to Claude uses your Anthropic API key, which Anthropic
bills per use — usually well under a cent per message. The app has built-in
daily and monthly spending limits so you can't get a surprise bill.

**Do I need the sign-in / admin features?**
No. The chat works with just your API key. Google Sign-In and the admin page are
optional extras (see below).

**Something went wrong / I see red error text.**
Most problems are one of: Python or Node not installed, the API key missing or
mistyped in `backend/.env`, or the app not restarted after a change. Re-check
Steps 1 and 3, then stop and start the app again.

---

## Optional extras

You can ignore all of this and still have a working chatbot.

### Google Sign-In and the admin page

If you want visitors to sign in with Google, and you want an admin page (to see
usage, switch the AI model, and adjust the persona's tone with sliders):

1. Create an OAuth Client ID at
   [console.cloud.google.com](https://console.cloud.google.com/) → APIs & Services
   → Credentials.
2. In `backend/.env`, set `GOOGLE_CLIENT_ID` to that client ID and set
   `ADMIN_EMAILS` to your own email address.
3. In `frontend/.env`, set `VITE_GOOGLE_CLIENT_ID` to the same client ID.
4. Restart the app. Sign in with the email you listed, and an "Admin" button
   appears.

### Bring Your Own Key (BYOK)

Signed-in users can paste their own Anthropic API key so their usage is billed to
them, not you. Nothing to configure — it's built in.

### Adjusting the persona's tone

On the admin page, five sliders (friendliness, enthusiasm, verbosity, humor,
sharing) let you nudge how the persona comes across, without editing files.

---

## Putting it on the internet (optional)

Running `./run.sh` only works on your own computer. To give the bot a public web
address, you deploy the two halves to free-tier hosting:

- **Backend** (the `backend/` folder + `Dockerfile`): deploy to a service like
  [Render](https://render.com/), Railway, or Fly.io as a Docker service. Set the
  environment variables from `backend/.env.example` there (especially
  `ANTHROPIC_API_KEY`). Add your website's address to `ALLOWED_ORIGINS`.
- **Frontend** (the `frontend/` folder): deploy to a service like
  [Netlify](https://www.netlify.com/) or Vercel. Set `VITE_API_URL` to your
  backend's public address (**no trailing slash**), plus `VITE_PERSONA_NAME`.

Deployment is more advanced than local use — each host has its own guides, and
you can do it later once the local version works.

---

## Running on Windows

`./run.sh` is written for Mac and Linux. On Windows you have two easy options:

- **Use WSL** (Windows Subsystem for Linux) — then `./run.sh` works as written.
- **Or run the two halves by hand** in two separate PowerShell windows:

  Window 1 (backend):
  ```
  cd backend
  python -m venv venv
  venv\Scripts\activate
  pip install -r requirements.txt
  uvicorn main:app --port 8000 --reload
  ```
  Window 2 (frontend):
  ```
  cd frontend
  npm install
  npm run dev
  ```
  Then open http://localhost:5173.

---

## How it fits together (for the curious)

```
Your browser  ─►  frontend/  (the chat page, built with React)
                     │
                     ▼
                  backend/   (a small Python server)
                     │  builds a "system prompt" from your persona/ files
                     ▼
                  Claude API  (Anthropic) ──► the reply, streamed back to you
```

- `persona/` — plain text files describing you. **This is the part you edit.**
- `backend/` — the server. `persona.py` turns your files into the AI's
  instructions; `main.py` handles the chat.
- `frontend/` — the web page people chat on.

You never have to touch the code to make the bot yours. Editing `persona/` is
enough.

---

## License

MIT — free to use, change, and share. See [LICENSE](LICENSE). If you publish
your own version, feel free to add your name to the copyright line.
