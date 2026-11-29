"""Experimental topic routing of public titles, never clinical inference."""
from __future__ import annotations
import hashlib
import json
import re
import unicodedata
from pathlib import Path
import numpy as np

SEED = 20261129
TOPICS = ["Uszczelnienie i kontakt", "Pokrycie i konstrukcja",
          "Przepływ, ciśnienie i pomiar", "Hemostaza i skrzeplina",
          "Przebudowa ściany", "Ekspozycja, IS–AHR i bariera"]
STOP = set("the a an of and or in on for to with by from at as is are et al using study effects effect".split())

def tokens(text):
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.lower()) if not unicodedata.combining(c))
    return [w for w in re.findall(r'\b[a-z0-9]{2,}\b', text) if w not in STOP]

def terms(text):
    words = tokens(text)
    return words + [' '.join(words[i:i+2]) for i in range(len(words)-1)]

class Vectorizer:
    def fit(self, texts):
        counts = {}
        for text in texts:
            for word in set(terms(text)):
                counts[word] = counts.get(word, 0) + 1
        self.vocabulary = sorted(counts, key=lambda w: (-counts[w], w))[:2048]
        if not self.vocabulary:
            raise ValueError('Empty training vocabulary')
        self.idf = np.array([np.log((1+len(texts))/(1+counts[w]))+1 for w in self.vocabulary])
        return self

    def transform(self, texts):
        index = {w:i for i,w in enumerate(self.vocabulary)}
        x = np.zeros((len(texts), len(index)))
        for row,text in enumerate(texts):
            for word in terms(text):
                if word in index: x[row,index[word]] += 1
        x = np.log1p(x) * self.idf
        x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        return x

    def coverage(self, text):
        words = set(tokens(text))
        known = set(self.vocabulary)
        return len(words & known)/max(len(words),1), len(words & known)

def sigmoid(z):
    e = np.exp(-np.abs(z))
    return np.where(z >= 0, 1/(1+e), e/(1+e))

def forward(params, x):
    if len(params)==4:
        h = np.tanh(x @ params[0] + params[1])
        return h @ params[2] + params[3], h
    return x @ params[0] + params[1], x

def loss_grad(params, x, y, l2=0.001):
    if not np.isfinite(x).all() or not np.isfinite(y).all() or any(not np.isfinite(p).all() for p in params):
        raise FloatingPointError('Nonfinite input, target or parameter')
    z,h = forward(params,x)
    loss = float(np.mean(np.logaddexp(0,z)-y*z))
    d = (sigmoid(z)-y)/y.size
    if len(params)==4:
        dh = (d @ params[2].T) * (1-h*h)
        grads = [x.T @ dh, dh.sum(0), h.T @ d, d.sum(0)]
    else:
        grads = [x.T @ d, d.sum(0)]
    for i in range(0,len(params),2):
        loss += l2 * float(np.sum(params[i]**2))/2
        grads[i] += l2*params[i]
    if not np.isfinite(loss) or any(not np.isfinite(g).all() for g in grads):
        raise FloatingPointError('Nonfinite loss or gradient')
    return loss, grads

def fit(x,y,xv,yv,hidden=32,seed=SEED):
    rng = np.random.default_rng(seed)
    sizes = [x.shape[1],hidden,y.shape[1]] if hidden else [x.shape[1],y.shape[1]]
    params = []
    for a,b in zip(sizes[:-1],sizes[1:]):
        radius = np.sqrt(6/(a+b))
        params.extend([rng.uniform(-radius,radius,(a,b)), np.zeros(b)])
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    best = [p.copy() for p in params]
    best_loss = loss_grad(params,xv,yv)[0]
    initial = loss_grad(params,x,y)[0]
    best_epoch = 0
    history = []
    for epoch in range(1,401):
        loss,grads = loss_grad(params,x,y)
        for i,g in enumerate(grads):
            m[i] = .9*m[i]+.1*g
            v[i] = .999*v[i]+.001*g*g
            params[i] -= .01*(m[i]/(1-.9**epoch))/(np.sqrt(v[i]/(1-.999**epoch))+1e-8)
        val = loss_grad(params,xv,yv)[0]
        history.append({'epoch':epoch,'training_bce_l2':loss,'validation_bce_l2':val})
        if val < best_loss:
            best_loss,best_epoch,best = val,epoch,[p.copy() for p in params]
        if epoch-best_epoch >= 40: break
    return best, {'initial_training_loss':initial,'restored_training_loss':loss_grad(best,x,y)[0],
                  'best_epoch':best_epoch,'epochs':len(history),'validation_loss':best_loss,'history':history}

def metrics(y,scores,threshold=.35):
    pred = scores>=threshold
    actual = y.astype(bool)
    tp = (pred & actual).sum(0)
    fp = (pred & ~actual).sum(0)
    fn = (~pred & actual).sum(0)
    precision = tp/np.maximum(tp+fp,1)
    recall = tp/np.maximum(tp+fn,1)
    f1 = 2*tp/np.maximum(2*tp+fp+fn,1)
    return {'macro_f1':float(np.mean(f1)),
            'micro_f1':float(2*tp.sum()/max(2*tp.sum()+fp.sum()+fn.sum(),1)),
            'threshold':threshold,'per_topic':[{'topic':t,'precision':float(p),'recall':float(r),
            'f1':float(f),'positive_test_works':int(n)} for t,p,r,f,n in zip(TOPICS,precision,recall,f1,actual.sum(0))]}

def split_works(records,assignments=None):
    """Identity has already been unioned. A work can occur in exactly one split."""
    rng = np.random.default_rng(SEED)
    split = {'train':[], 'validation':[], 'test':[]}
    if assignments:
        for r in records:
            prior={assignments[a] for a in r['aliases'] if a in assignments}
            if len(prior)>1: raise ValueError('New identity link crosses frozen splits; manual resolution required')
            if prior: part=prior.pop()
            else:
                n=int(hashlib.sha256((str(SEED)+r['work_id']).encode()).hexdigest()[:8],16)%100
                part='train' if n<60 else ('validation' if n<80 else 'test')
            split[part].append(r)
        if any(not rows for rows in split.values()):raise ValueError('Empty frozen split')
        return split
    for topic in range(len(TOPICS)):
        group = [r for r in records if min(r['labels'])==topic]
        group = sorted(group,key=lambda r:r['work_id'])
        rng.shuffle(group)
        if len(group)<3:
            raise ValueError(f'Fewer than 3 independent work groups for topic {TOPICS[topic]}')
        nval = max(1,int(len(group)*.2)); ntest = max(1,int(len(group)*.2))
        split['validation'] += group[:nval]
        split['test'] += group[nval:nval+ntest]
        split['train'] += group[nval+ntest:]
    return split

def target(records):
    y = np.zeros((len(records),len(TOPICS)))
    for i,r in enumerate(records): y[i,r['labels']] = 1
    return y

def policy_prediction(vectorizer,params,titles):
    result=np.zeros((len(titles),len(TOPICS)))
    accepted=[]
    for i,title in enumerate(titles):
        suggestions,_,_=suggest((vectorizer,params,{}),title)
        accepted.append(bool(suggestions))
        for suggestion in suggestions:result[i,TOPICS.index(suggestion['topic'])]=1
    return result,np.array(accepted,dtype=bool)

def policy_report(vectorizer,params,records):
    pred,accepted=policy_prediction(vectorizer,params,[r['title'] for r in records])
    y=target(records)
    return {'kind':'deployed_top3_with_coverage_and_abstention',
      'coverage':float(accepted.mean()),'accepted_works':int(accepted.sum()),'total_works':len(records),
      'all_works_metrics':metrics(y,pred,threshold=.5),
      'accepted_works_metrics':metrics(y[accepted],pred[accepted],threshold=.5) if accepted.any() else None,
      'clinical_validation':False,'independent_expert_validation':False}

def train(records, output,assignments=None):
    output = Path(output)
    output.mkdir(parents=True,exist_ok=False)
    split = split_works(records,assignments)
    vectorizer = Vectorizer().fit([r['title'] for r in split['train']])
    x = {k:vectorizer.transform([r['title'] for r in v]) for k,v in split.items()}
    y = {k:target(v) for k,v in split.items()}
    params,history = fit(x['train'],y['train'],x['validation'],y['validation'])
    linear,linear_history = fit(x['train'],y['train'],x['validation'],y['validation'],hidden=0)
    centroids = y['train'].T @ x['train']
    centroids /= np.maximum(np.linalg.norm(centroids,axis=1,keepdims=True),1e-12)
    scores = sigmoid(forward(params,x['test'])[0])
    report = {'corpus_size':len(records),'train_size':len(split['train']),
       'val_size':len(split['validation']),'test_size':len(split['test']),
       'metrics':{'mlp':metrics(y['test'],scores),
       'centroid':metrics(y['test'],x['test'] @ centroids.T,threshold=.25),
       'linear':metrics(y['test'],sigmoid(forward(linear,x['test'])[0])),
       'frequency':metrics(y['test'],np.broadcast_to(y['train'].mean(0),y['test'].shape))},
       'label_origin':'weak_collection_topic_labels_not_mechanism_truth',
       'input_kind':'ledger_titles_only_including_editorial_short_titles',
       'clinical_validation':False,'independent_expert_validation':False,
       'status':'experimental_topic_router_requires_manual_review',
       'seed':SEED,'architecture':[x['train'].shape[1],32,len(TOPICS)],
       'trained_parameter_count':sum(p.size for p in params),
       'routing_policy':policy_report(vectorizer,params,split['test']),
       'test_reused_from_previous_version':bool(assignments),
       'protocol':{'max_epochs':400,'patience':40,'l2':.001,'learning_rate':.01,
                   'mlp_threshold':.35,'centroid_threshold':.25,'max_vocabulary':2048},
       'limitations':['Small, English-dominated title corpus with weak labels.',
         'No calibration of sigmoid scores; scores are not cause probabilities.',
         'Same-publication aliases grouped; unknown shared cohorts may remain.',
         'This frozen test cannot be reused for repeated model selection.',
         'No temporal test or independently labelled validation dataset yet.']}
    arrays = {f'p{i}':p for i,p in enumerate(params)}
    arrays.update(idf=vectorizer.idf,centroids=centroids)
    np.savez(output/'weights.npz',**arrays)
    info = {'vocabulary':vectorizer.vocabulary,'topics':TOPICS,'report':report}
    (output/'model.json').write_text(json.dumps(info,ensure_ascii=False,indent=2))
    (output/'training_history.json').write_text(json.dumps({'mlp':history,'linear':linear_history},indent=2))
    (output/'split.json').write_text(json.dumps({k:[r['work_id'] for r in v] for k,v in split.items()},indent=2))
    (output/'corpus.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report

def load(output):
    output = Path(output)
    info = json.loads((output/'model.json').read_text())
    if info['topics'] != TOPICS: raise ValueError('Unsupported topic order')
    vectorizer = Vectorizer()
    vectorizer.vocabulary = info['vocabulary']
    with np.load(output/'weights.npz',allow_pickle=False) as a:
        vectorizer.idf = a['idf'].copy()
        params = [a[f'p{i}'].copy() for i in range(4)]
    sizes = [len(vectorizer.vocabulary),32,len(TOPICS)]
    if [p.shape for p in params] != [(sizes[0],sizes[1]),(sizes[1],),(sizes[1],sizes[2]),(sizes[2],)]:
        raise ValueError('Invalid network dimensions')
    if vectorizer.idf.shape!=(sizes[0],) or any(not np.isfinite(p).all() for p in params+[vectorizer.idf]):
        raise ValueError('Invalid weights or vectorizer')
    if (output/'policy_audit.json').exists():
        info['report']['routing_policy']=json.loads((output/'policy_audit.json').read_text())
    return vectorizer,params,info['report']

def suggest(model,title):
    vectorizer,params,_ = model
    coverage,count = vectorizer.coverage(title)
    if coverage < .15 or count<2:
        return [], 'Za mało znanych słów; przegląd ręczny.', coverage
    scores = sigmoid(forward(params,vectorizer.transform([title]))[0])[0]
    if float(scores.max()) < .35:
        return [], 'Sieć nie wskazała dostatecznie wyraźnego tematu; przegląd ręczny.', coverage
    suggestions = [{'topic':TOPICS[i],'score':float(scores[i])} for i in np.argsort(-scores)[:3] if scores[i]>=.35]
    return suggestions,'Eksperymentalna sugestia tematu; niezweryfikowana etykieta i nie dowód przyczyny.',coverage

def fingerprint(records):
    return hashlib.sha256(json.dumps(records,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
