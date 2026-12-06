import numpy as np
from scipy.ndimage import gaussian_filter as blur, map_coordinates
from PIL import Image
for i in range(3):
 r=np.random.default_rng(42+i); shape=(760,1100); y,x=np.indices(shape)
 def field(s):
  a=blur(r.normal(size=shape),s);return a/a.std()
 f=field(13+i*3)+.45*field(27)+.14*field(5)+.055*field(2)
 z=np.tanh(1.3*f);dy,dx=np.gradient(z)
 a=98+59*z-390*(dx+dy)+21*np.exp(-((f-.65)/.42)**2)+field(2)*5+r.normal(0,8,shape)+field(50)*9
 Image.fromarray(np.uint8(np.clip(a,0,255))).save('dist/sample%d.jpg'%i,quality=88)
