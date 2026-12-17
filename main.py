"""PAC QUEST - entry point."""

from game.app import App


def main():
    app = App()
    try:
        app.run()
    finally:
        app.shutdown()


if __name__ == "__main__":
    main()
