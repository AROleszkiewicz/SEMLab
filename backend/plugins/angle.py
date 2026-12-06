from core import *
def run(a,v,m,p):
 q=points(p,3,a);u=q[0]-q[1];b=q[2]-q[1];den=np.linalg.norm(u)*np.linalg.norm(b)
 if den==0:fail('Angle needs three distinct points.')
 return result('Angle',np.degrees(np.arccos(np.clip(np.dot(u,b)/den,-1,1))),'°',points=q.tolist())
