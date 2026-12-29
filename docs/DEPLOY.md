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
- Every change pushed to `main` updates the online app. If it still shows the old
  version, choose **Manage app**, the three dots, **Reboot app**.
- The app sleeps after 12 hours without visitors. Anyone can wake it with one
  click, so open it shortly before you present it.
- The server gives an app at most 2 CPU cores (stated by Streamlit in February
  2024) and slows it down for a while when it computes a lot. The app therefore runs
  only two searches side by side there, and finds slightly worse timetables than a
  laptop does in the same time.
- One search runs at a time. A second visitor waits for the first to finish.
