"""Start-up script used to build the .exe."""
import os
import sys
from pathlib import Path

from streamlit.web import cli

if __name__ == "__main__":
    bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    home = Path(sys.executable).parent if getattr(sys, "frozen", False) else bundle
    os.environ["MIGRATESURE_HOME"] = str(home)  # run history is kept beside the .exe
    sys.path.insert(0, str(bundle))
    sys.argv = ["streamlit", "run", str(bundle / "app.py"), "--global.developmentMode=false",
                "--browser.gatherUsageStats=false", "--server.address=localhost",
                "--server.showEmailPrompt=false", "--server.headless=false", "--server.maxUploadSize=50",
                "--theme.base=light", "--theme.primaryColor=#2563eb"]
    sys.exit(cli.main())
