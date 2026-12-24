from fastapi import FastAPI, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, String, Integer, DateTime, text
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime, timedelta
from typing import List
import requests
import os

DATABASE_URL = os.getenv("DATABASE_URL")
TIDB_MYSQL_URL = os.environ.get("TIDB_MYSQL_URL")
GITHUB_F1_CALENDAR_URL = "https://raw.githubusercontent.com/armandosantangeli-ops/F1-data-commercial/refs/heads/main/Calendar.json"
ODDS_API_KEY = os.environ.get("ODDS_API_KEY")
engine = create_engine(TIDB_MYSQL_URL,pool_recycle=3600,pool_pre_ping=True,connect_args={"connect_timeout": 10,"ssl": {"ca": "/etc/ssl/certs/ca-certificates.crt"}})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Match(Base):
    __tablename__ = "partite_multisport"
    id = Column(Integer, primary_key=True, index=True)
    evento_id = Column(String(50), unique=True, index=True)
    sport = Column(String(50), index=True)          
    lega_id = Column(String(50), index=True)        
    partita = Column(String(255))                   
    squadra_casa = Column(String(100), index=True)  
    squadra_ospite = Column(String(100), index=True)
    data = Column(String(50))
    punti_casa = Column(Integer, nullable=True)
    punti_trasferta = Column(Integer, nullable=True)

class MotorsportEvent(Base):
    __tablename__ = "calendario_motorsport"
    id = Column(Integer, primary_key=True, index=True)
    evento_id = Column(String(50), unique=True, index=True) 
    sport = Column(String(50), index=True)          
    lega_id = Column(String(50), index=True)        
    round = Column(Integer)
    gran_premio = Column(String(150), index=True)                   
    circuito = Column(String(150))  
    localita = Column(String(100))
    nazione = Column(String(100))
    sessione_tipo = Column(String(50)) # Memorizza l'etichetta della sessione
    data_gara = Column(String(50))
    orario_gara = Column(String(50))

class AppConfig(Base):
    __tablename__ = "app_config_multisport"
    chiave = Column(String(50), primary_key=True)
    valore_datetime = Column(DateTime, nullable=True)

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Backend Sportivo Equivalente Multi-Sport")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

# 🚀 AGGIORNATO: Aggiunte solo Champions League e Nations League sotto la chiave "Soccer"
# 🚀 AGGIORNATO: Aggiunti Europa League, Baseball (MLB) e Tennis (ATP)
LEGHE_SUPPORTATE = {
    "Soccer": [
        {"id": "soccer_italy_serie_a", "nome": "Serie A"}, 
        {"id": "soccer_italy_serie_b", "nome": "Serie B"},
        {"id": "soccer_epl", "nome": "English Premier League"},
        {"id": "soccer_uefa_champs_league", "nome": "Champions League"},
        {"id": "soccer_uefa_europa_league", "nome": "Europa League"},
        {"id": "soccer_uefa_nations_league", "nome": "Nations League"}
    ],
    "Basketball": [
        {"id": "basketball_nba", "nome": "NBA"}
    ],
    "Baseball": [
        {"id": "baseball_mlb", "nome": "MLB"}
    ],
    "Tennis": [
        {"id": "tennis_atp_finals", "nome": "ATP"}
    ],
    "Boxe": [
        {"id": "boxing_boxing", "nome": "BOXE"}
    ],
    "Formula 1": [
        {"id": "formula_1_2027", "nome": "F1 2027"}
    ]
}



import threading
import time
import requests
import urllib3
from datetime import datetime
from sqlalchemy import text

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SYNC_IN_CORSO = set()
API_LOCK = threading.Lock()

def sincronizza_lega_api(lega_id: str, sport_nome: str):
    if lega_id in SYNC_IN_CORSO:
        return
    SYNC_IN_CORSO.add(lega_id)

    try:
        is_motorsport_sport = sport_nome in ["Formula 1", "MotoGP", "Superbike"]

        if not is_motorsport_sport and not ODDS_API_KEY:
            print(f"[ERRORE CONFIG] ODDS_API_KEY mancante per {lega_id}")
            return

        url = (
            "https://raw.githubusercontent.com/sportstimes/f1/refs/heads/main/_db/f1/2027.json"
            if is_motorsport_sport
            else f"https://api.the-odds-api.com/v4/sports/{lega_id}/events?apiKey={ODDS_API_KEY}"
        )
        headers = {"User-Agent": "Mozilla/5.0"}

        try:
            with API_LOCK:
                if not is_motorsport_sport:
                    time.sleep(0.5)
                response = requests.get(url, headers=headers, timeout=15, verify=False)

            if response.status_code != 200 or not response.text.strip():
                print(f"[AVVISO API] {lega_id}: status={response.status_code}, body='{response.text[:150]}'")
                return
            res = response.json()
        except Exception as ex:
            print(f"[ERRORE HTTP] {lega_id}: {ex}")
            return

        db = SessionLocal()
        try:
            id_eventi_correnti = []
            if isinstance(res, (list, dict)):
                eventi = res.get("races", []) if isinstance(res, dict) else res

                for e in eventi:
                    if is_motorsport_sport:
                        sessions = e.get("sessions", {})
                        nomi_it = {
                            "fp1": "Prove Libere 1", "fp2": "Prove Libere 2", "fp3": "Prove Libere 3",
                            "sprintQualifying": "Qualifiche Sprint", "sprint": "Gara Sprint",
                            "qualifying": "Qualifiche", "gp": "gara"
                        }
                        try:
                            round_num = int(e.get('round', 0))
                        except Exception:
                            round_num = 0

                        for s_tipo, s_time in sessions.items():
                            if not s_time or not isinstance(s_time, str) or "T" not in s_time:
                                continue

                            prefix = "".join(sport_nome.lower().split())
                            ev_id = f"{prefix}_2027_round_{round_num}_{s_tipo}"
                            id_eventi_correnti.append(ev_id)

                            parti_iso = str(s_time).split("T")
                            data_ev, ora_ev = parti_iso[0], parti_iso[1].replace("Z", "")

                            lbl = nomi_it.get(s_tipo, s_tipo.upper())
                            gp_name = str(e.get('name', 'Unknown')).replace("Grand Prix", "").replace("GP", "").strip()
                            gran_premio_str = f"GP {gp_name}"

                            g = db.query(MotorsportEvent).filter(MotorsportEvent.evento_id == ev_id).first()
                            if not g:
                                db.add(MotorsportEvent(
                                    evento_id=ev_id, sport=sport_nome, lega_id=str(lega_id).strip(),
                                    round=round_num, gran_premio=gran_premio_str,
                                    circuito=e.get('location', 'Unknown Circuit'),
                                    localita=e.get('vagueName', 'Unknown City'),
                                    nazione=gp_name, sessione_tipo=lbl, data_gara=data_ev, orario_gara=ora_ev
                                ))
                            else:
                                g.gran_premio = gran_premio_str
                                g.circuito = e.get('location', 'Unknown Circuit')
                                g.localita = e.get('vagueName', 'Unknown City')
                                g.nazione = gp_name
                                g.sessione_tipo = lbl
                                g.data_gara = data_ev
                                g.orario_gara = ora_ev
                    else:
                        if not e.get("id") or not e.get("home_team") or not e.get("away_team"):
                            continue

                        ev_id = str(e["id"]).strip()
                        id_eventi_correnti.append(ev_id)
                        data_raw = e.get("commence_time")

                        if data_raw and "T" in str(data_raw):
                            parti_iso = str(data_raw).split("T")
                            data_ev, ora_ev = parti_iso[0], parti_iso[1].replace("Z", "")
                        else:
                            data_ev, ora_ev = "0000-00-00", "00:00:00"

                        MAPPA_SQUADRE = {
                            "Atalanta BC": "Atalanta", "Inter Milan": "Inter",
                            "AC Milan": "Milan", "AS Roma": "Roma", "Tottenham Hotspur": "Tottenham"
                        }
                        casa = MAPPA_SQUADRE.get(e['home_team'], e['home_team'])
                        ospite = MAPPA_SQUADRE.get(e['away_team'], e['away_team'])
                        part = f"{casa} vs {ospite}"

                        match = db.query(Match).filter(Match.evento_id == ev_id).first()
                        if not match:
                            db.add(Match(
                                evento_id=ev_id, sport=sport_nome, lega_id=str(lega_id).strip(),
                                partita=part, squadra_casa=casa, squadra_ospite=ospite,
                                data=f"{data_ev}T{ora_ev}"
                            ))
                        else:
                            match.partita = part
                            match.squadra_casa = casa
                            match.squadra_ospite = ospite
                            match.data = f"{data_ev}T{ora_ev}"

                db.commit()

                oggi = datetime.now().strftime("%Y-%m-%d")
                if id_eventi_correnti:
                    if is_motorsport_sport:
                        db.query(MotorsportEvent).filter(
                            MotorsportEvent.lega_id == str(lega_id).strip(),
                            MotorsportEvent.data_gara < oggi,
                            ~MotorsportEvent.evento_id.in_(id_eventi_correnti)
                        ).delete(synchronize_session=False)
                    else:
                        db.query(Match).filter(
                            Match.lega_id == str(lega_id).strip(),
                            Match.data < oggi,
                            ~Match.evento_id.in_(id_eventi_correnti)
                        ).delete(synchronize_session=False)

                db.execute(
                    text("INSERT INTO app_config_multisport (chiave, valore_datetime) VALUES (:k, :v) ON DUPLICATE KEY UPDATE valore_datetime = :v"),
                    {"k": f"sync_{lega_id}", "v": datetime.now()}
                )
                db.commit()
                print(f"[OK] Sincronizzato: {sport_nome} ({lega_id})")
        except Exception as ex:
            db.rollback()
            print(f"[ERRORE DB SINC] {lega_id}: {ex}")
        finally:
            db.close()
    finally:
        SYNC_IN_CORSO.discard(lega_id)



@app.get("/api/opzioni-sport")
def ottieni_sport_e_leghe():
    return {"status": "success", "struttura_sport": LEGHE_SUPPORTATE}

CACHE_SQUADRE = {}  # Dizionario: {lega_id: {"timestamp": datetime, "squadre": [...]}}

@app.get("/api/squadre")
def ottieni_squadre_per_lega(lega_id: str):
    lega_id_clean = str(lega_id).strip()
    ora = datetime.now()

    # Restituisce dalla RAM se scaricata negli ultimi 5 minuti
    if lega_id_clean in CACHE_SQUADRE:
        entry = CACHE_SQUADRE[lega_id_clean]
        if (ora - entry["timestamp"]).total_seconds() < 300:
            return {"status": "success", "lega_id": lega_id_clean, "squadre": entry["squadre"]}

    db = SessionLocal()
    try:
        if any(x in lega_id_clean.lower() for x in ["formula", "motogp", "superbike", "motorsport"]):
            gps = db.query(MotorsportEvent.gran_premio).filter(MotorsportEvent.lega_id == lega_id_clean).distinct().all()
            lista = sorted([g[0] for g in gps if g and g[0]])
        else:
            case = db.query(Match.squadra_casa).filter(Match.lega_id == lega_id_clean).distinct().all()
            tras = db.query(Match.squadra_ospite).filter(Match.lega_id == lega_id_clean).distinct().all()
            lista = sorted(list(set([t[0] for t in case + tras if t and t[0]])))

        CACHE_SQUADRE[lega_id_clean] = {"timestamp": ora, "squadre": lista}
        return {"status": "success", "lega_id": lega_id_clean, "squadre": lista}
    finally:
        db.close()


# Cache in memoria per evitare query ripetute al DB (durata: 60 secondi)
CACHE_EVENTI = {"timestamp": None, "dati": []}
CACHE_DURATA_SECONDI = 60

@app.get("/api/eventi-personalizzati")
def ottieni_eventi_filtrati(background_tasks: BackgroundTasks, squadre: List[str] = Query(None)):
    ora = datetime.now()

    # 1. Se la cache è valida (meno di 60 secondi), filtra direttamente in memoria senza toccare il DB
    if CACHE_EVENTI["timestamp"] and (ora - CACHE_EVENTI["timestamp"]).total_seconds() < CACHE_DURATA_SECONDI:
        tutti_eventi = CACHE_EVENTI["dati"]
    else:
        db = SessionLocal()
        try:
            motorsport_vuota = db.query(MotorsportEvent.id).first() is None

            for sp, leghe in LEGHE_SUPPORTATE.items():
                for lg in leghe:
                    cfg = db.query(AppConfig).filter(AppConfig.chiave == f"sync_{lg['id']}").first()
                    forza_sync = (sp == "Formula 1" and motorsport_vuota)
                    if forza_sync or not cfg or (ora - cfg.valore_datetime) > timedelta(minutes=6):
                        background_tasks.add_task(sincronizza_lega_api, lg['id'], sp)

            oggi_str = ora.strftime("%Y-%m-%d")
            res_match = db.query(Match).filter(Match.data >= oggi_str).all()
            res_motor = db.query(MotorsportEvent).filter(MotorsportEvent.data_gara >= oggi_str).all()
        finally:
            db.close()

        output_f1 = [{
            "evento_id": m.evento_id, "sport": m.sport, "lega_id": m.lega_id, "data": m.data_gara,
            "evento_nome": f"{m.gran_premio}", "nome_gp_pulito": m.gran_premio,
            "circuito": m.circuito, "localita": m.localita, "nazione": m.nazione,
            "orario": m.orario_gara, "sessione_tipo": m.sessione_tipo, "is_motorsport": True
        } for m in res_motor]

        output_team = [{
            "evento_id": t.evento_id, "sport": t.sport, "lega_id": t.lega_id,
            "data": t.data.split("T")[0] if "T" in str(t.data) else t.data,
            "orario": t.data.split("T")[1] if "T" in str(t.data) else "00:00:00",
            "squadra_casa": t.squadra_casa, "squadra_ospite": t.squadra_ospite,
            "punti_casa": t.punti_casa, "punti_trasferta": t.punti_trasferta, "is_motorsport": False
        } for t in res_match]

        tutti_eventi = sorted(output_f1 + output_team, key=lambda x: (x['data'], x.get('orario', '00:00:00')))
        
        # Salva tutti gli eventi in cache
        CACHE_EVENTI["timestamp"] = ora
        CACHE_EVENTI["dati"] = tutti_eventi

    # 2. Applica l'eventuale filtro squadre in memoria (istantaneo)
    if squadre:
        set_squadre = set(squadre)
        filtrati = [
            e for e in tutti_eventi
            if (e["is_motorsport"] and e["nome_gp_pulito"] in set_squadre)
            or (not e["is_motorsport"] and (e["squadra_casa"] in set_squadre or e["squadra_ospite"] in set_squadre))
        ]
    else:
        filtrati = tutti_eventi

    return {"status": "success", "conteggio": len(filtrati), "data": filtrati}










