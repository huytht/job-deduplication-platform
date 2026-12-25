"""Locked-sample error coding from the annotator's notes; labels remain read-only.

Primary causes below were reviewed on all 83 distinct/high pairs. They are an
analysis of the supplied adjudication, not a second independent gold annotation.
"""
import csv,hashlib,json
from pathlib import Path
from collections import Counter,defaultdict

def main():
    root=Path('outputs/eval');source=root/'pairs_labeled.csv'
    assert hashlib.sha256(source.read_bytes()).hexdigest()=='c3be0c01aa64ebdfab07a32f040b07e534d4567ccaa4a34491ae72d11fd0fa59'
    rows=list(csv.DictReader(source.open(newline='')));meta={x['pair_id']:x for x in csv.DictReader((root/'pairs_to_label_metadata.csv').open(newline=''))}
    nongeo={
    'ITX-89fd49e04bdcdacf':'language_experience_role',
    'ITX-d5fcc23174d85a75':'role_or_specialization','ITX-e08922fc942e490d':'role_or_specialization','ITX-f15df3f807319826':'role_or_specialization','ITX-c3be0c374b0fb0fd':'role_or_specialization','ITX-9a034abe588d3b74':'role_or_specialization',
    'ITX-40e5603a52812e4f':'experience_in_text','ITX-84c7a4a7d838b355':'experience_in_text','ITX-4a0eadc8f48d632f':'experience_in_text','ITX-a8007467acd2025d':'experience_in_text','ITX-7c8ef6f1eeeca87a':'experience_in_text',
    'ITX-70d7a5be9a80d57c':'brand_or_store_chain'}
    selected=[x for x in rows if x['label']=='distinct' and meta[x['pair_id']]['stratum'].startswith('high/')]
    assert len(selected)==83 and set(nongeo).issubset({x['pair_id'] for x in selected})
    coding=[]
    for x in selected:
        note=x['note'].casefold();geo=x['pair_id'] not in nongeo
        assert x['location_norm_low']==x['location_norm_high']
        assert not geo or any(k in note for k in ['địa','tỉnh','chi nhánh','khu vực','phạm vi','huyện'])
        coding.append(dict(pair_id=x['pair_id'],company_name=x['company_name_low'],stratum=meta[x['pair_id']]['stratum'],weight=float(meta[x['pair_id']]['w_h']),primary_cause='actual_work_area_diff' if geo else nongeo[x['pair_id']],same_location_norm=True,explicit_hq_in_annotator_note=geo and 'trụ sở' in note,title_low=x['job_title_low'],title_high=x['job_title_high'],location_norm=x['location_norm_low'],annotator_evidence=x['note']))
    out=root/'labeled_evaluation_20261225'
    def write(name,rs):
        with (out/name).open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    write('high_distinct_cause_coding.csv',coding)
    counts=Counter(x['primary_cause'] for x in coding);totalw=sum(x['weight'] for x in coding)
    write('high_distinct_causes.csv',[dict(cause=c,n=n,share_of_83=n/83,weighted_share_among_high_distinct=sum(x['weight'] for x in coding if x['primary_cause']==c)/totalw) for c,n in counts.most_common()])
    companies=defaultdict(list)
    for x in coding:companies[x['company_name']].append(x)
    write('high_distinct_companies.csv',[dict(company_name=c,n_distinct=len(xs),n_actual_area_diff=sum(x['primary_cause']=='actual_work_area_diff' for x in xs),n_explicit_hq_note=sum(x['explicit_hq_in_annotator_note'] for x in xs),weighted_error_mass=sum(x['weight'] for x in xs)) for c,xs in sorted(companies.items(),key=lambda kv:(-len(kv[1]),kv[0]))])
    info={'high_distinct_n':83,'same_location_norm_n':83,'actual_work_area_diff_n':sum(x['primary_cause']=='actual_work_area_diff' for x in coding),'explicit_hq_annotator_note_n':sum(x['explicit_hq_in_annotator_note'] for x in coding),'basis':'All 83 notes and title pairs reviewed; geography evidence derives from supplied annotator reasoning. HQ ownership is not independently verified against a corporate registry.','scope':'Pair-level sampled high errors only; not graph-cluster error prevalence.'}
    (out/'error_cause_method.json').write_text(json.dumps(info,ensure_ascii=False,indent=2));print(info)
if __name__=='__main__':main()
