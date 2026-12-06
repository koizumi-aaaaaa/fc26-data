"""FC26 career save reader. Standard library only; never writes to the save."""
import argparse
import csv
import json
import os
import struct
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

SIGNATURE = b"DB\x00\x08\x00\x00\x00\x00"
RATINGS = dict(zip(
    "ovr acceleration sprint_speed agility balance jumping strength stamina aggression interceptions att_position reactions vision composure gk_diving gk_reflexes gk_kicking gk_handling gk_positioning ball_control crossing curve def_awareness dribbling finishing fk_accuracy heading_accuracy long_passing long_shots penalties short_passing shot_power sliding_tackle standing_tackle volleys".split(),
    "UERs SPge NrcP RRQB onkY URGo nmgT XjDq iTce wWzG XsFD YCnI ZoOK jlQJ xrSG eYFI kqda GBGj yfhq MgwU wGOH YFaA SJKz nEbM xJZL VgKc aReg kerE CsBG AGsE vObb ohpV PhuM CsyD Dydz".split()
))
POSITIONS = dict(enumerate("GK SW RWB RB RCB CB LCB LB LWB RDM CDM LDM RM RCM CM LCM LM RAM CAM LAM RF CF LF RW ST? ST LW".split()))
POSITIONS[24] = "ST"  # FIFA enum 24 is RS; prefer explicit below
POSITIONS.update({24:"RS",25:"ST",26:"LS",27:"LW",23:"RW"})
# Conventional FIFA position enum: LF=22, RW=23, RS=24, ST=25, LS=26, LW=27.
TABLE_KEYS = {
    "CZUM": set(RATINGS.values()) | set("ykFq tHlO QCfa Vqpv enmm WVIU ypBQ qvmK wZQU mpuH".split()),
    "RrqT": {"ykFq","mCXg","JFiY"},
    "lyxL": {"mCXg","AUsv"},
    "TcEm": {"ykFq"},
    "IOmq": {"ykFq"},
    "DvsP": {"ykFq","mCXg","cmGX"},
    "TtHG": {"ykFq","Amxm","Xxmh","HBfc","JMld"},
}
def u32(b, p):
    return struct.unpack_from("<I", b, p)[0]

def decode_tables(data):
    if not data.startswith(b"FBCHUNKS"):
        raise ValueError("FBCHUNKS セーブではありません")
    tables = {}
    cursor = 0
    while (start := data.find(SIGNATURE, cursor)) >= 0:
        cursor = start + len(SIGNATURE)
        if start + 24 > len(data):
            continue
        length, count = u32(data,start+8), u32(data,start+16)
        end = start + length
        base = start + 28 + count*8
        if not 0 < count <= 4096 or not base <= end <= len(data):
            continue
        directory = [struct.unpack_from("<4sI",data,start+24+i*8) for i in range(count)]
        offsets = sorted({offset for _,offset in directory} | {end-base})
        for tag,offset in directory:
            name = tag.decode("ascii",errors="replace")
            if name not in TABLE_KEYS:
                continue
            p = base + offset
            limit = base + next((x for x in offsets if x > offset),end-base)
            if not base <= p <= limit-36 or limit > end:
                raise ValueError(f"不正なテーブル境界: {name}")
            size = u32(data,p+4)
            count_rows = struct.unpack_from("<H",data,p+18)[0]
            fields = data[p+24]
            q = p+36+fields*16
            if not size or q+size*count_rows > limit:
                raise ValueError(f"不正なレコード境界: {name}")
            selected = {}
            for i in range(fields):
                typ,bit,key,width = struct.unpack_from("<II4sI",data,p+36+i*16)
                key = key.decode("ascii",errors="replace")
                if key not in TABLE_KEYS[name]:
                    continue
                if typ not in (0,3) or not width or bit+width > size*8 or (typ==0 and (bit%8 or width%8)):
                    raise ValueError(f"未対応フィールド: {name}.{key}")
                selected[key] = (typ,bit,width)
            missing = TABLE_KEYS[name]-selected.keys()
            if missing:
                raise ValueError(f"未対応スキーマ: {name}: {sorted(missing)}")
            rows = []
            for i in range(count_rows):
                record = data[q+i*size:q+(i+1)*size]
                value = int.from_bytes(record,"little")
                rows.append({key: ((value>>bit)&((1<<width)-1)) if typ==3 else record[bit//8:(bit+width)//8].split(b"\0",1)[0].decode("utf-8",errors="replace")
                             for key,(typ,bit,width) in selected.items()})
            if name in tables:
                raise ValueError(f"重複テーブル: {name}")
            tables[name] = rows
    missing = TABLE_KEYS.keys()-tables.keys()
    if missing:
        raise ValueError(f"必要なテーブルがありません: {sorted(missing)}")
    return tables

def read_mapping(path):
    if path is None:
        return {}
    with path.open(encoding="utf-8-sig") as f:
        obj = json.load(f)
    if not isinstance(obj,dict) or not all(isinstance(v,str) for v in obj.values()):
        raise ValueError("名前対応表は ID: 名前 のJSONオブジェクトを指定してください")
    return obj

def rating(raw):
    return min(99,raw+1)

def export_rows(tables, team_id=None, aliases=None, names=None):
    aliases, names = aliases or {}, names or {}
    teams = {r["mCXg"]:r["AUsv"] for r in tables["lyxL"]}
    links = defaultdict(set)
    for r in tables["RrqT"]:
        links[r["mCXg"]].add(r["ykFq"])
    if team_id is None:
        active = {r["ykFq"] for r in tables["TcEm"]}
        scores = sorted(((len(ids & active),tid) for tid,ids in links.items()
                         if "Youth Squad" not in teams.get(tid,"")),reverse=True)
        if not scores or scores[0][0] == 0 or (len(scores)>1 and scores[0][0]==scores[1][0]):
            raise ValueError("所属クラブを特定できません。list-teams / --team-id を使用してください")
        team_id = scores[0][1]
    if team_id not in teams or team_id not in links:
        raise ValueError("無効な team-id")
    senior = links[team_id]
    academy_candidates = {r["ykFq"] for r in tables["IOmq"]}
    academy = set().union(*(ids for tid,ids in links.items() if teams.get(tid,"").startswith("Youth Squad"))) & academy_candidates
    academy -= senior
    wages = {}
    for row in tables["DvsP"]:
        key = (row["mCXg"],row["ykFq"])
        if key in wages and wages[key] != row["cmGX"]:
            wages[key] = None
        else:
            wages[key] = row["cmGX"]
    matches = defaultdict(list)
    for row in tables["TtHG"]:
        if 1 < row["Amxm"] <= 121:
            matches[row["ykFq"]].append(row)
    output = []
    private_potential = {}
    for row in tables["CZUM"]:
        pid = row["ykFq"]
        if pid not in senior and pid not in academy:
            continue
        is_youth = pid in academy
        name = aliases.get(str(pid))
        if not name:
            first = names.get(str(row["tHlO"]),"")
            last = names.get(str(row["QCfa"]),"")
            name = " ".join(x for x in (first,last) if x) or names.get(str(row["Vqpv"])) or f"ID {pid}"
        wage = wages.get((team_id,pid)) if not is_youth else None
        if is_youth:
            options = {v for (tid,p),v in wages.items() if p==pid and teams.get(tid,"").startswith("Youth Squad")}
            wage = next(iter(options)) if len(options)==1 else None
        ms = matches[pid]
        public = dict(player_id=pid,name=name,group="academy" if is_youth else "senior",
                      position=POSITIONS.get(row["wZQU"],str(row["wZQU"])),
                      nationality_id=row["enmm"],
                      birthdate=(date(1582,10,14)+timedelta(days=row["WVIU"])).isoformat(),
                      height_cm=row["ypBQ"]+130,contract_until=row["qvmK"] or None,
                      weekly_wage=wage,annualized_wage=None if wage is None else wage*52,
                      logged_appearances=len(ms),logged_minutes=sum(m["Amxm"]-1 for m in ms),
                      logged_avg_rating=round(sum(m["Xxmh"]-1 for m in ms)/len(ms),2) if ms else None)
        public.update({key:rating(row[code]) for key,code in RATINGS.items()})
        private_potential[pid] = rating(row["mpuH"])
        output.append(public)
    if not output or not any(p["group"]=="senior" for p in output):
        raise ValueError("クラブの選手データを取得できません")
    for p in output:
        peers = [q for q in output if q["group"]=="senior" and q["position"]==p["position"] and q["player_id"]!=p["player_id"]]
        peer = max(peers,key=lambda q:q["ovr"],default=None)
        ceiling = private_potential[p["player_id"]]
        p["scouting_report"] = (
            f"{peer['name']}に並ぶかもしれない" if peer and ceiling >= peer["ovr"]-2 else
            "主力を争える可能性がある" if peer and ceiling >= peer["ovr"]-7 else
            "成長を見守りたい選手" if peer else "同ポジションの比較対象が不足"
        )
    output.sort(key=lambda p:(p["group"]!="senior",-p["ovr"],p["player_id"]))
    return team_id,teams[team_id],output

def atomic_write(path, writer):
    fd,temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8-sig" if path.suffix==".csv" else "utf-8",newline="") as f:
            writer(f)
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def write_export(out, team_id, team_name, players):
    out.mkdir(parents=True,exist_ok=True)
    def write_csv(f):
        writer=csv.DictWriter(f,fieldnames=list(players[0]))
        writer.writeheader()
        writer.writerows(players)
    atomic_write(out/"players.csv",write_csv)
    atomic_write(out/"players.json",lambda f:json.dump(
        {"schema_version":1,"team_id":team_id,"team_name":team_name,
         "notes":["給与の通貨は未確認","年俸は週給×52","試合ログはシーズン総成績とは限らない","内部POTは非公開"],
         "players":players},f,ensure_ascii=False,indent=2))

def main():
    ap=argparse.ArgumentParser(description="FC26 セーブ読み取り専用エクスポーター")
    ap.add_argument("save",type=Path)
    ap.add_argument("--out",type=Path,default=Path("out"))
    ap.add_argument("--team-id",type=int)
    ap.add_argument("--list-teams",action="store_true")
    ap.add_argument("--aliases",type=Path,help="選手ID→名前のローカルJSON")
    ap.add_argument("--names",type=Path,help="ゲームの名前ID→名前のローカルJSON")
    ap.add_argument("--club-name",help="作成クラブの表示名")
    args=ap.parse_args()
    try:
        if not args.save.name.startswith("CmMgr"):
            raise ValueError("監督キャリアの CmMgr ファイルを選択してください")
        tables=decode_tables(args.save.read_bytes())
        if args.list_teams:
            for row in sorted(tables["lyxL"],key=lambda x:x["AUsv"]):
                print(row["mCXg"],row["AUsv"])
            return 0
        tid,name,players=export_rows(tables,args.team_id,read_mapping(args.aliases),read_mapping(args.names))
        write_export(args.out,tid,args.club_name or name,players)
        counts=Counter(p["group"] for p in players)
        print(f"出力完了: senior={counts['senior']}, academy={counts['academy']} / {args.out}")
        return 0
    except (OSError,ValueError,struct.error) as e:
        print(f"エラー: {e}",file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
