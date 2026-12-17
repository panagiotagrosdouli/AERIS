import csv,json,statistics,pytest
from aeris.evidence import pavement_voi_evidence,PAVEMENT_POLICIES,PAVEMENT_METRICS

def test_pavement_grid_and_loss(tmp_path):
    folds=[{"fold":i,"evaluation_sections":10,"review_capacity":1,"positives":2,"highways":[str(i)]} for i in range(5)]
    rows=[]
    for i in range(5):
        for q in (.8,.95):
            for b in (.05,.1):
                for seed in range(5000,5005):
                    for p in PAVEMENT_POLICIES:
                        rows.append(dict(fold=i,quality=q,inspection_fraction=b,seed=seed,policy=p,loss_per_section=.5,oracle_regret_per_section=0.,brier=.1,inspections=int(p!="prior_only"),flags=1,tp=1,fp=0,fn=1,positive_sections=2))
    t={"metrics":{"source_csv_sha256":{"2020":"fixture"},"evaluation_sections":50,"training_transitions_total":100,"highways":5}}
    m={**t["metrics"],"origin":"observed PCI labels with simulated inspection","training_target_years":[2021,2022],"evaluation_target_year":2023,"folds":folds,"runs":500,"summary":{}}
    for q in (.8,.95):
        for b in (.05,.1):
            m["summary"][f"{q}:{b}"]={p:{k:statistics.mean(r[k] for r in rows if r["quality"]==q and r["inspection_fraction"]==b and r["policy"]==p) for k in PAVEMENT_METRICS} for p in PAVEMENT_POLICIES}
    (tmp_path/"summary.json").write_text(json.dumps(m))
    def save():
        with (tmp_path/"metrics.csv").open("w") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    save()
    assert pavement_voi_evidence(tmp_path,t)["paired_loss"]["0.8:0.05"]["entropy"]["ties"]==5
    rows[0]["loss_per_section"]=.4;save()
    with pytest.raises(ValueError):pavement_voi_evidence(tmp_path,t)
