-- NOTE: fixed after attempt-2 parse failure (parenthesized URL get). Attempt-2 landing evidence does not rely on this script.
-- Tight URL poller for Safari window id 40345. Returns deduped "elapsedMs URL" lines.
-- Stops 8s after exams.sidevv.xyz first seen (and after leaving it once), or after 150s.
tell application "Safari"
	set out to ""
	set lastUrl to ""
	set t0 to (current date)
	set examsSince to -1
	set leftExams to false
	set iter to 0
	repeat 4000
		set iter to iter + 1
		try
			set u to (URL of current tab of window id 40345)
		on error
			set u to "(error)"
		end try
		set elapsed to (current date) - t0
		if u is not lastUrl then
			set out to out & elapsed & " " & u & linefeed
			set lastUrl to u
		end if
		if u contains "accounts.google.com" then set leftExams to true
		if u contains "exams.sidevv.xyz" and leftExams then
			if examsSince is -1 then set examsSince to elapsed
			if elapsed - examsSince >= 8 then exit repeat
		end if
		if elapsed > 150 then exit repeat
		delay 0.02
	end repeat
	return out
end tell
