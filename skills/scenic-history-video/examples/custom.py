"""示意图从城墙拐角沿河移向第二座桥。"""
from PIL import Image, ImageDraw
import math


def river(shot,index,t,size):
    w,h=size
    im=Image.new("RGB",size,"#efe6d2")
    d=ImageDraw.Draw(im)
    pan=round(w*.38*t)
    def x(u):
        return round(w*u)-pan
    def y(v):
        return round(h*v)
    for i in range(19):
        pts=[(a,y(.56+.047*math.sin((a+pan)/w*5)+i*.009)) for a in range(-4,w+5,4)]
        d.line(pts,"#548393" if i%4==0 else "#a5c2c3",10)
    # 城墙与城门口留出南北通道，右端实转九十度。
    wall=[(x(-.04),y(.24)),(x(.76),y(.24)),(x(.76),y(.42))]
    for width,color in ((72,"#4e504a"),(56,"#a69c89"),(29,"#d2bea1")):
        d.line(wall,color,width,joint="curve")
    for i in range(18):
        a=x(i*.044)
        d.rectangle((a-10,y(.24)-42,a+10,y(.24)-20),"#5d5951")
    for i in range(5):
        a=y(.24+i*.04)
        d.rectangle((x(.76)+19,a-10,x(.76)+41,a+10),"#5d5951")
    gate=x(.32)
    d.rectangle((gate-72,y(.24)-51,gate+72,y(.24)+50),"#5a4138")
    for dy in (-50,15):
        d.polygon([(gate-84,y(.24)+dy),(gate+84,y(.24)+dy),(gate+63,y(.24)+dy+34),(gate-63,y(.24)+dy+34)],"#3e6261")
    for u,color,width in ((.32,"#827867",82),(1.12,"#963f32",58)):
        a=x(u)
        for dx in (-1,1):
            d.line((a+dx*width//2,y(.4),a+dx*width//2,y(.89)),color,15)
        for b in range(y(.4),y(.89),15):
            d.line((a-width//2+6,b,a+width//2-6,b),"#dad3bd" if u<1 else "#c77c50",12)
        if u>1:
            for b in (y(.43),y(.87)):
                d.line((a-51,b,a+51,b),color,14)
                for dx in (-40,40):
                    d.ellipse((a+dx-8,b-8,a+dx+8,b+8),"#f4bd62")
    return im,[]
