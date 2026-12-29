# Put the app online

Streamlit Community Cloud runs the app from this GitHub repository, free of
charge. You need to be an administrator of the repository.

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **Create app** and say that you already have an app.
3. Choose this repository, branch `main` and file `app.py`.
4. Under **Advanced settings**, choose Python 3.12.
5. Optional: enter a name for the address under **App URL**.
6. Deploy, wait for the page to open and press Create my timetable once to test it.

Good to know:

- Anyone with the link can use the app. It offers a table for own lessons and the benchmark problems,
  because `data/college/` is not on GitHub.
- Every change pushed to `main` updates the online app.
- The app sleeps after 12 hours without visitors. Anyone can wake it with one
  click, so open it shortly before you present it.
- The server gives an app at most 2 CPU cores (stated by Streamlit in February
  2024). The four searches share them, so the same search time finds slightly
  worse timetables than a laptop does. Use a longer search time online.
- One search runs at a time. A second visitor waits for the first to finish.
