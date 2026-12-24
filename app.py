"""The web app. Start it with: python -m streamlit run app.py"""

# The search starts extra processes, and each of them loads this file again.
# They must not draw the page, and without the import they start much lighter.
if __name__ == "__main__":
    from timetabler.page import main

    main()
