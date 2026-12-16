from fastapi import FastAPI, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, String, Integer, DateTime, text
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime, timedelta
from typing import List
import requests
import os

DATABASE_URL = os.environ.get("DATABASE_URL")
AIVEN_MYSQL_URL = os.environ.get("AIVEN_MYSQL_URL")
GITHUB_F1_CALENDAR_URL = "https://raw.githubusercontent.com/armandosantangeli-ops/F1-data-commercial/refs/heads/main/Calendar.json"

engine = create_engine(AIVEN_MYSQL_URL, pool_recycle=3600, pool_pre_ping=True, connect_args={"connect_timeout": 5})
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
        {"id": "tennis_atp_finals", "nome": "ATP"}
    ],
    "Formula 1": [
        {"id": "formula_1_2026", "nome": "Calendario F1 2026"}
    ]
}



import requests
import urllib3
from datetime import datetime
from sqlalchemy import text

# Disabilita i warning SSL per le chiamate con verify=False
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def sincronizza_lega_api(lega_id: str, sport_nome: str):
    db = SessionLocal()
    # Determina l'URL corretto a seconda se sia uno sport motoristico o di squadra
    is_motorsport_sport = sport_nome in ["Formula 1", "MotoGP", "Superbike"]
    url = "https://raw.githubusercontent.com/sportstimes/f1/refs/heads/main/_db/f1/2026.json" if is_motorsport_sport else f"https://api.the-odds-api.com/v4/sports/{lega_id}/events?apiKey=2b8a1b8b1266b3a7ffc144b36fb7ddcf"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=15, verify=False)
        if response.status_code != 200: 
            return
        res = response.json()
        id_eventi_correnti = []
        
        if isinstance(res, list) or isinstance(res, dict):
            eventi = res.get("races", []) if isinstance(res, dict) else res
            
            for e in eventi:
                if is_motorsport_sport:
                    # ==========================================================================
                    # LOGICA MOTORSPORT COMUNE (F1, MotoGP, ecc.)
                    # ==========================================================================
                    sessions = e.get("sessions", {})
                    nomi_it = {
                        "fp1": "Prove Libere 1", "fp2": "Prove Libere 2", "fp3": "Prove Libere 3",
                        "sprint_qualifying": "Qualifiche Sprint", "sprint": "Gara Sprint",
                        "qualifying": "Qualifiche", "gp": "gara"
                    }
                    
                    try:
                        round_num = int(e.get('round', 0))
                    except:
                        round_num = 0

                    for s_tipo, s_time in sessions.items():
                        if not s_time or not isinstance(s_time, str) or "T" not in s_time: 
                            continue
                        
                        prefix = "".join(sport_nome.lower().split())
                        ev_id = f"{prefix}_2026_round_{round_num}_{s_tipo}"
                        id_eventi_correnti.append(ev_id)
                        
                        s_time_str = str(s_time)
                        parti_iso = s_time_str.split("T")
                        data_ev = parti_iso[0]                  
                        ora_ev = parti_iso[1].replace("Z", "")  

                        lbl = nomi_it.get(s_tipo, s_tipo.upper())
                        gp_name = str(e.get('name', 'Unknown')).replace("Grand Prix", "").replace("GP", "").strip()
                        gran_premio_str = f"GP {gp_name}"
                        circuito_str = e.get('location', 'Unknown Circuit')
                        localita_str = e.get('vagueName', 'Unknown City')
                        nazione_str = gp_name
                        
                        try:
                            g = db.query(MotorsportEvent).filter(MotorsportEvent.evento_id == ev_id).first()
                            if not g:
                                db.add(MotorsportEvent(
                                    evento_id=ev_id, sport=sport_nome, lega_id=str(lega_id).strip(),
                                    round=round_num, gran_premio=gran_premio_str,
                                    circuito=circuito_str, localita=localita_str,
                                    nazione=nazione_str, sessione_tipo=lbl, data_gara=data_ev, orario_gara=ora_ev
                                ))
                                db.flush()
                            else:
                                g.gran_premio = gran_premio_str
                                g.circuito = circuito_str
                                g.localita = localita_str
                                g.nazione = nazione_str
                                g.sessione_tipo = lbl
                                g.data_gara = data_ev
                                g.orario_gara = ora_ev
                        except Exception:
                            db.rollback()
                            continue
                else:
                    # ==========================================================================
                    # LOGICA SPORT DI SQUADRA (Calcio, Basket, Baseball, Tennis)
                    # ==========================================================================
                    if not e.get("id") or not e.get("home_team") or not e.get("away_team"): 
                        continue
                        
                    ev_id = str(e["id"]).strip()
                    id_eventi_correnti.append(ev_id)
                    data_raw = e.get("commence_time")
                    
                    if data_raw and "T" in str(data_raw):
                        s_time_str = str(data_raw)
                        parti_iso = s_time_str.split("T")
                        data_ev = parti_iso[0]                  
                        ora_ev = parti_iso[1].replace("Z", "")  
                    else:
                        data_ev = "0000-00-00"
                        ora_ev = "00:00:00"
                        
                    MAPPA_SQUADRE = {
                        "Atalanta BC": "Atalanta",
                        "Inter Milan": "Inter",
                        "AC Milan": "Milan",
                        "AS Roma": "Roma",
                        "Tottenham Hotspur": "Tottenham"
                    }
                    
                    squadra_casa_pulita = MAPPA_SQUADRE.get(e['home_team'], e['home_team'])
                    squadra_ospite_pulita = MAPPA_SQUADRE.get(e['away_team'], e['away_team'])
                        
                    part = f"{squadra_casa_pulita} vs {squadra_ospite_pulita}"
                    try:
                        match = db.query(Match).filter(Match.evento_id == ev_id).first()
                        if not match:
                            db.add(Match(
                                evento_id=ev_id, 
                                sport=sport_nome, 
                                lega_id=str(lega_id).strip(), 
                                partita=part, 
                                squadra_casa=squadra_casa_pulita,   
                                squadra_ospite=squadra_ospite_pulita, 
                                data=f"{data_ev}T{ora_ev}"
                            ))
                            db.flush()
                        else:
                            match.partita = part
                            match.squadra_casa = squadra_casa_pulita
                            match.squadra_ospite = squadra_ospite_pulita
                            match.data = f"{data_ev}T{ora_ev}"
                    except Exception:
                        db.rollback()
                        continue

            db.commit()
            
            oggi = datetime.now().strftime("%Y-%m-%d")
            if id_eventi_correnti:
                if is_motorsport_sport:
                    db.query(MotorsportEvent).filter(MotorsportEvent.lega_id == str(lega_id).strip(), MotorsportEvent.data_gara < oggi, ~MotorsportEvent.evento_id.in_(id_eventi_correnti)).delete(synchronize_session=False)
                else:
                    db.query(Match).filter(Match.lega_id == str(lega_id).strip(), Match.data < oggi, ~Match.evento_id.in_(id_eventi_correnti)).delete(synchronize_session=False)
            
            db.execute(text("INSERT INTO app_config_multisport (chiave, valore_datetime) VALUES (:k, :v) ON DUPLICATE KEY UPDATE valore_datetime = :v"), {"k": f"sync_{lega_id}", "v": datetime.now()})
            db.commit()
            print(f"[OK] Sincronizzato con successo: {sport_nome} ({lega_id})")
            
    except Exception as ex:
        db.rollback()
        print(f"[ERRORE GENERALE SINC] Fallito {lega_id}: {ex}")
    finally: 
        db.close()










@app.get("/api/opzioni-sport")
def ottieni_sport_e_leghe(): return {"status": "success", "struttura_sport": LEGHE_SUPPORTATE}

@app.get("/api/squadre")
def ottieni_squadre_per_lega(lega_id: str):
    db = SessionLocal()
    # 🚀 AGGIORNATO: Riconosce come motorsport qualsiasi ID contenente formula, motogp o superbike
    if any(x in lega_id.lower() for x in ["formula", "motogp", "superbike", "motorsport"]):
        gps = db.query(MotorsportEvent.gran_premio).filter(MotorsportEvent.lega_id == str(lega_id).strip()).distinct().all()
        lista = sorted([g[0] for g in gps if g and g[0]])
    else:
        case = db.query(Match.squadra_casa).filter(Match.lega_id == str(lega_id).strip()).distinct().all()
        tras = db.query(Match.squadra_ospite).filter(Match.lega_id == str(lega_id).strip()).distinct().all()
        lista = sorted(list(set([t[0] for t in case + tras if t and t[0]])))
    db.close()
    return {"status": "success", "lega_id": lega_id, "squadre": lista}


@app.get("/api/eventi-personalizzati")
def ottieni_eventi_filtrati(background_tasks: BackgroundTasks, squadre: List[str] = Query(None)):
    db = SessionLocal()
    for sp, leghe in LEGHE_SUPPORTATE.items():
        for lg in leghe:
            cfg = db.query(AppConfig).filter(AppConfig.chiave == f"sync_{lg['id']}").first()
            if not cfg or (datetime.now() - cfg.valore_datetime) > timedelta(hours=1):
                background_tasks.add_task(sincronizza_lega_api, lg['id'], sp)
                
    # 1. Calcolo del momento temporale odierno
    oggi_str = datetime.now().strftime("%Y-%m-%d")
    
    # 2. Query Calcio e Basket (Mostra solo partite odierne o future)
    q_match = db.query(Match).filter(Match.data >= oggi_str)
    if squadre: q_match = q_match.filter(Match.squadra_casa.in_(squadre) | Match.squadra_ospite.in_(squadre))
    res_match = q_match.all()
    
    # 3. Query F1 (Mostra solo sessioni a partire dalla prossima in programma)
    q_motor = db.query(MotorsportEvent).filter(MotorsportEvent.data_gara >= oggi_str)
    if squadre: q_motor = q_motor.filter(MotorsportEvent.gran_premio.in_(squadre))
    res_motor = q_motor.all()
    db.close()
    
    output_f1 = [{
        "evento_id": m.evento_id, 
        "sport": m.sport, 
        "lega_id": m.lega_id, 
        "data": m.data_gara,
        "evento_nome": f"{m.gran_premio}", 
        "nome_gp_pulito": m.gran_premio,
        "circuito": m.circuito, 
        "localita": m.localita, 
        "nazione": m.nazione,
        "orario": m.orario_gara, 
        "sessione_tipo": m.sessione_tipo, 
        "is_motorsport": True
    } for m in res_motor]
    
    output_team = [{
        "evento_id": t.evento_id, 
        "sport": t.sport, 
        "lega_id": t.lega_id, 
        # 🏁 FISSATO: Estrae l'indice [0] e [1] per passare stringhe pulite e non array!
        "data": t.data.split("T")[0] if "T" in str(t.data) else t.data,
        "orario": t.data.split("T")[1] if "T" in str(t.data) else "00:00:00",
        "squadra_casa": t.squadra_casa, 
        "squadra_ospite": t.squadra_ospite,
        "punti_casa": t.punti_casa, 
        "punti_trasferta": t.punti_trasferta, 
        "is_motorsport": False
    } for t in res_match]



    
    # Unisce e ordina in tempo reale le sessioni in ordine cronologico crescente
    tutti_eventi = sorted(output_f1 + output_team, key=lambda x: (x['data'], x.get('orario', '00:00:00')))
    return {"status": "success", "conteggio": len(tutti_eventi), "data": tutti_eventi}

