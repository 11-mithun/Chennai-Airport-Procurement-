from waitress import serve
from app import create_app
from app.config import Config


def resume(app):
    """If the generator was already started (admin UI or `app.cli bootstrap`), resume the simulator and the periodic rescoring after a restart."""
    w = app.extensions["writer"]; rows = dict(w.submit(lambda c: [tuple(r) for r in c.execute("SELECT key,value FROM runtime_state WHERE key IN ('generator_started','generator_config')").fetchall()]))
    if rows.get("generator_started") == "1":
        speed = int((rows.get("generator_config") or "speed=1").split("=")[1]); app.extensions["rescorer"].start(); app.extensions["sim"].start(speed, run_thread=True)


if __name__ == "__main__":
    app = create_app(); resume(app)
    serve(app, host=Config.HOST, port=Config.PORT, threads=16)
