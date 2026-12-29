"""The web app. Start it with: python -m streamlit run app.py"""

import sys
import threading


def load_newest():
    """The page, from the newest files.

    An update of the online app replaces the files while the program keeps running.
    The page would then use the old code from memory, and the extra processes of the
    search the new files. The two do not understand each other.
    """
    import streamlit as st

    with vars(sys).setdefault("_timetabler_loading", threading.Lock()):  # one visitor at a time
        import timetabler

        if not hasattr(timetabler, "LOADED") or timetabler.LOADED != timetabler.stamp():
            for name in [n for n in sys.modules if n.split(".")[0] == "timetabler"]:
                del sys.modules[name]
            import timetabler
        from timetabler import page

    if st.session_state.get("code", timetabler.LOADED) != timetabler.LOADED:
        st.session_state.clear()  # results made by the old code
        st.toast("The app was updated, so this page started again.")
    st.session_state.code = timetabler.LOADED
    return page


# The search starts extra processes, and each of them loads this file again.
# They must not draw the page, and without the import they start much lighter.
if __name__ == "__main__":
    load_newest().main()
