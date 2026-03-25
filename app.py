from flask import Flask, render_template, request, redirect, url_for, session
import copy
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "criczn_secret")

def default_match():
    return {
        "team1": "", "team2": "",
        "team1_score": 0, "team2_score": 0,
        "team1_wickets": 0, "team2_wickets": 0,
        "team1_wides": 0, "team2_wides": 0,
        "team1_no_balls": 0, "team2_no_balls": 0,
        "team1_overs": 0, "team2_overs": 0,
        "team1_balls": 0, "team2_balls": 0,
        "team1_players": [], "team2_players": [],
        "team1_batters": {}, "team2_batters": {},
        "team1_bowlers": {}, "team2_bowlers": {},
        "team1_current_batsmen": {"striker": "", "non_striker": ""},
        "team2_current_batsmen": {"striker": "", "non_striker": ""},
        "team1_current_bowler": "", "team2_current_bowler": "",
        "innings": 1, "total_overs_limit": 20, "target": 0,
        "man_of_match": "", "wickets_log": [],
        "fall_of_wickets": [], "ball_by_ball": [],
        "status": "setup",
        "innings1_batting": "team1",
        "innings2_batting": "team2",
    }


def bat_key(match):
    return match["innings1_batting"] if match["innings"] == 1 else match["innings2_batting"]


def bowl_key(match):
    return match["innings2_batting"] if match["innings"] == 1 else match["innings1_batting"]


def save_history(match):
    history = session.get("history", [])
    history.append(copy.deepcopy(match))
    if len(history) > 30:
        history = history[-30:]
    session["history"] = history


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/setup", methods=["POST"])
def setup():
    match = default_match()
    match["team1"] = request.form["team1"]
    match["team2"] = request.form["team2"]
    match["total_overs_limit"] = int(request.form["overs"])

    for name in request.form["team1_players"].split(","):
        name = name.strip()
        if name:
            match["team1_players"].append(name)
            match["team1_batters"][name] = {
                "runs": 0, "balls": 0, "fours": 0,
                "sixes": 0, "out": False, "dismissal": "not out"
            }

    for name in request.form["team2_players"].split(","):
        name = name.strip()
        if name:
            match["team2_players"].append(name)
            match["team2_batters"][name] = {
                "runs": 0, "balls": 0, "fours": 0,
                "sixes": 0, "out": False, "dismissal": "not out"
            }

    match["innings1_batting"] = "team1"
    match["innings2_batting"] = "team2"
    match["status"] = "openers"
    session["match"] = match
    session["history"] = []
    return redirect(url_for("scoring"))


@app.route("/scoring")
def scoring():
    match = session.get("match", default_match())
    match["_bt"] = bat_key(match)
    match["_bl"] = bowl_key(match)
    return render_template("scoring.html", match=match)


@app.route("/set_openers", methods=["POST"])
def set_openers():
    match = session["match"]
    bt = bat_key(match)
    bl = bowl_key(match)

    striker = request.form["striker"]
    non_striker = request.form["non_striker"]
    bowler = request.form["bowler"]

    match[f"{bt}_current_batsmen"] = {"striker": striker, "non_striker": non_striker}

    if bowler not in match[f"{bl}_bowlers"]:
        match[f"{bl}_bowlers"][bowler] = {"balls": 0, "runs": 0, "wickets": 0}
    match[f"{bl}_current_bowler"] = bowler
    match["status"] = "scoring"
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/ball", methods=["POST"])
def ball():
    match = session["match"]
    action = request.form["action"]
    bt = bat_key(match)
    bl = bowl_key(match)

    batsmen = match[f"{bt}_current_batsmen"]
    striker = batsmen["striker"]
    bowler = match[f"{bl}_current_bowler"]
    bs = match[f"{bt}_batters"][striker]
    bw = match[f"{bl}_bowlers"][bowler]

    save_history(match)
    log = ""

    if action == "wide":
        match[f"{bt}_score"] += 1
        match[f"{bt}_wides"] += 1
        bw["runs"] += 1
        log = "Wd"

    elif action == "no_ball":
        session["match"] = match
        return redirect(url_for("no_ball_runs"))

    elif action in ("bye", "leg_bye"):
        match[f"{bt}_score"] += 1
        _add_legal_ball(match, bt)
        bs["balls"] += 1
        bw["balls"] += 1
        _swap_strike(match, bt)
        log = "B" if action == "bye" else "Lb"

    else:
        runs = int(action)
        match[f"{bt}_score"] += runs
        _add_legal_ball(match, bt)
        bs["runs"] += runs
        bs["balls"] += 1
        bw["runs"] += runs
        bw["balls"] += 1
        if runs == 4:
            bs["fours"] += 1
        if runs == 6:
            bs["sixes"] += 1
        if runs % 2 == 1:
            _swap_strike(match, bt)
        log = str(runs)

    match["ball_by_ball"].append(log)
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/no_ball_runs")
def no_ball_runs():
    match = session.get("match", default_match())
    match["_bt"] = bat_key(match)
    match["_bl"] = bowl_key(match)
    return render_template("no_ball.html", match=match)


@app.route("/no_ball_submit", methods=["POST"])
def no_ball_submit():
    match = session["match"]
    runs = int(request.form.get("runs", 0))
    bt = bat_key(match)
    bl = bowl_key(match)

    batsmen = match[f"{bt}_current_batsmen"]
    striker = batsmen["striker"]
    bowler = match[f"{bl}_current_bowler"]
    bs = match[f"{bt}_batters"][striker]
    bw = match[f"{bl}_bowlers"][bowler]

    total = 1 + runs
    match[f"{bt}_score"] += total
    match[f"{bt}_no_balls"] += 1
    bw["runs"] += total
    bs["balls"] += 1
    bs["runs"] += runs
    if runs == 4:
        bs["fours"] += 1
    if runs == 6:
        bs["sixes"] += 1
    if runs % 2 == 1:
        _swap_strike(match, bt)

    log = f"Nb+{runs}" if runs > 0 else "Nb"
    match["ball_by_ball"].append(log)
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/wicket", methods=["POST"])
def wicket():
    match = session["match"]
    bt = bat_key(match)
    bl = bowl_key(match)
    batsmen = match[f"{bt}_current_batsmen"]
    bowler = match[f"{bl}_current_bowler"]
    out_b = request.form["out_batsman"]
    wtype = request.form["wicket_type"]
    fielder = request.form.get("fielder", "").strip()

    save_history(match)

    match[f"{bt}_wickets"] += 1
    _add_legal_ball(match, bt)

    if out_b in match[f"{bt}_batters"]:
        match[f"{bt}_batters"][out_b]["balls"] += 1

    bw = match[f"{bl}_bowlers"][bowler]
    bw["balls"] += 1
    if wtype != "Run Out":
        bw["wickets"] += 1

    dmap = {
        "Bowled": f"b {bowler}",
        "Caught": f"c {fielder or 'Unknown'} b {bowler}",
        "Run Out": f"run out ({fielder or 'Unknown'})",
        "LBW": f"lbw b {bowler}",
        "Stumped": f"st {fielder or 'Unknown'} b {bowler}",
    }
    dismissal = dmap.get(wtype, wtype)

    if out_b in match[f"{bt}_batters"]:
        match[f"{bt}_batters"][out_b]["out"] = True
        match[f"{bt}_batters"][out_b]["dismissal"] = dismissal

    score = match[f"{bt}_score"]
    wickets = match[f"{bt}_wickets"]
    overs = f"{match[f'{bt}_overs']}.{match[f'{bt}_balls']}"
    match["wickets_log"].append(f"{out_b} {dismissal} at {score}/{wickets} ({overs})")
    match["fall_of_wickets"].append(f"{score}/{wickets} — {out_b}")
    match["ball_by_ball"].append("W")

    if batsmen["striker"] == out_b:
        batsmen["striker"] = ""
    elif batsmen["non_striker"] == out_b:
        batsmen["non_striker"] = ""

    innings_ended = _check_innings_end(match, bt)

    if not innings_ended:
        if match["status"] != "new_bowler":
            match["status"] = "new_batter"

    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/new_batter", methods=["POST"])
def new_batter():
    match = session["match"]
    bt = bat_key(match)
    name = request.form.get("new_batter", "").strip()

    if not name:
        if match["innings"] == 1:
            match["status"] = "innings_break"
            match["target"] = match[f"{bt}_score"] + 1
        else:
            match["status"] = "result"
        session["match"] = match
        return redirect(url_for("scoring"))

    if name not in match[f"{bt}_batters"]:
        match[f"{bt}_batters"][name] = {
            "runs": 0, "balls": 0, "fours": 0,
            "sixes": 0, "out": False, "dismissal": "not out"
        }

    if match[f"{bt}_current_batsmen"]["striker"] == "":
        match[f"{bt}_current_batsmen"]["striker"] = name
    else:
        match[f"{bt}_current_batsmen"]["non_striker"] = name

    match["status"] = "scoring"
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/new_bowler", methods=["POST"])
def new_bowler():
    match = session["match"]
    bl = bowl_key(match)
    name = request.form.get("new_bowler", "").strip()

    if not name:
        return redirect(url_for("scoring"))

    if name not in match[f"{bl}_bowlers"]:
        match[f"{bl}_bowlers"][name] = {"balls": 0, "runs": 0, "wickets": 0}
    match[f"{bl}_current_bowler"] = name
    match["status"] = "scoring"
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/start_second_innings", methods=["POST"])
def start_second_innings():
    match = session["match"]
    bt = bat_key(match)

    match["innings"] = 2
    match["target"] = match[f"{bt}_score"] + 1
    match["ball_by_ball"] = []
    match["team1_current_batsmen"] = {"striker": "", "non_striker": ""}
    match["team2_current_batsmen"] = {"striker": "", "non_striker": ""}
    match["team1_current_bowler"] = ""
    match["team2_current_bowler"] = ""
    match["status"] = "openers"
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/swap", methods=["POST"])
def swap():
    match = session["match"]
    bt = bat_key(match)
    b = match[f"{bt}_current_batsmen"]
    b["striker"], b["non_striker"] = b["non_striker"], b["striker"]
    session["match"] = match
    return redirect(url_for("scoring"))


@app.route("/undo", methods=["POST"])
def undo():
    history = session.get("history", [])
    if history:
        session["match"] = history.pop()
        session["history"] = history
    return redirect(url_for("scoring"))


@app.route("/reset")
def reset():
    session["match"] = default_match()
    session["history"] = []
    return redirect(url_for("index"))


def _swap_strike(match, bt):
    b = match[f"{bt}_current_batsmen"]
    b["striker"], b["non_striker"] = b["non_striker"], b["striker"]


def _add_legal_ball(match, bt):
    match[f"{bt}_balls"] += 1
    if match[f"{bt}_balls"] == 6:
        match[f"{bt}_balls"] = 0
        match[f"{bt}_overs"] += 1
        _swap_strike(match, bt)
        if not _check_innings_end(match, bt):
            match["status"] = "new_bowler"


def _check_innings_end(match, bt):
    overs = match[f"{bt}_overs"]
    limit = match["total_overs_limit"]
    wickets = match[f"{bt}_wickets"]

    if overs >= limit or wickets >= 10:
        if match["innings"] == 1:
            match["status"] = "innings_break"
        else:
            match["status"] = "result"
        return True
    return False


if __name__ == "__main__":
    app.run(debug=True)