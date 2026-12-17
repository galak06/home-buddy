-- Sara.app: opening updates her from GitHub main (update.sh), starts her and the portal, quitting the app (Dock or Cmd+Q) stops her
-- A pid file, not pkill by name: a name match would also hit unrelated shells that mention the command
property dir : "__DIR__" -- setup.sh puts the project folder here

on stopSara()
	do shell script "cd " & quoted form of dir & " && { [ -f sara.pid ] && kill $(cat sara.pid) 2>/dev/null; rm -f sara.pid; true; }"
end stopSara

on run
	stopSara()
	do shell script "cd " & quoted form of dir & " && { [ -f sara.log ] && mv sara.log sara.log.1; true; } && ./update.sh > sara.log 2>&1; { nohup .venv/bin/python -u main.py >> sara.log 2>&1 & echo $! > sara.pid; }"
	repeat 30 times
		delay 2
		try
			do shell script "curl -sf -o /dev/null -m 2 http://127.0.0.1:8765/"
			exit repeat
		end try
	end repeat
	open location "http://127.0.0.1:8765"
end run

on quit
	stopSara()
	continue quit
end quit
