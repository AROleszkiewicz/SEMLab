from core import *
def run(a,v,m,p):
 sigma=float(p.get('sigma',1.5))
 if not .1<=sigma<=15:fail('Sigma must be 0.1–15 pixels.')
 return result('Gaussian smoothing',sigma,'px σ',overlay=png(cv2.GaussianBlur(v,(0,0),sigma)))
