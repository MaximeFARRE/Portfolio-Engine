property projectPath : "/Users/macbook/Documents/Projet perso/Portfolio-Engine"
property pidFile : "/tmp/portfolio-engine-studio.pid"
property logFile : "/tmp/portfolio-engine-studio.log"
property studioURL : "http://127.0.0.1:8000"

on run
	try
		set choice to button returned of (display dialog "Portfolio Engine Studio" with title "Portfolio Engine" buttons {"Arrêter", "Ouvrir", "Démarrer"} default button "Démarrer")
	on error number -128
		return
	end try

	if choice is "Démarrer" then
		set status to do shell script "if [ -f " & quoted form of pidFile & " ] && kill -0 $(cat " & quoted form of pidFile & ") 2>/dev/null; then echo running; else rm -f " & quoted form of pidFile & "; cd " & quoted form of projectPath & "; nohup /bin/zsh -lc 'exec uv run python -m portfolio_engine.app.cli' > " & quoted form of logFile & " 2>&1 & echo $! > " & quoted form of pidFile & "; echo started; fi"
		if status is "started" then delay 2
		open location studioURL
		if status is "running" then open location studioURL
	else if choice is "Ouvrir" then
		open location studioURL
	else if choice is "Arrêter" then
		do shell script "if [ -f " & quoted form of pidFile & "; then pid=$(cat " & quoted form of pidFile & "); kill \"$pid\" 2>/dev/null || true; rm -f " & quoted form of pidFile & "; fi"
		display notification "Le serveur Portfolio Engine a été arrêté." with title "Portfolio Engine"
	end if
end run
