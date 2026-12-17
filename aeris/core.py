"""Numerically stable binary Bayesian observation model."""
import math

def entropy(p):
    if not 0 <= p <= 1:
        raise ValueError("probability outside [0,1]")
    return 0.0 if p in (0, 1) else -p*math.log2(p)-(1-p)*math.log2(1-p)

def update(p, positive, sensitivity, specificity):
    a,b = (sensitivity, 1-specificity) if positive else (1-sensitivity, specificity)
    d = p*a+(1-p)*b
    return p*a/d if d else p

def information_gain(p, sensitivity, specificity):
    q = p*sensitivity+(1-p)*(1-specificity)
    return max(0.0, entropy(p)-q*entropy(update(p,True,sensitivity,specificity))-(1-q)*entropy(update(p,False,sensitivity,specificity)))

def distance_m(a,b):
    lat1,lon1,lat2,lon2 = map(math.radians, (*a,*b))
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371008.8*2*math.asin(math.sqrt(min(1,max(0,h))))
