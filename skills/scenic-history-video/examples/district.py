"""德胜门相对尺度验证样例。输出独立的 sandbox 段，不写项目。"""
import json
parts=[]
def block(name,kind,at,size,**extra):
    parts.append(dict(years=[1439,1915],id=name,kind=kind,at=at,size=size,**extra))

block("south","gate",[0,0,0],[39.8,26.6,12.36],arches=[[0,6,4]],bays=7,roof=[31.5,16.8,5],floors=[6,5])
for side in (-1,1):
    block("flank"+str(side),"wall",[side*90,0,0],[138,16,12])
    for i,(a,b) in enumerate([(8,33),(55,78)]):
        block("wall"+str(side)+str(i),"wall",[39*side,(a+b)/2,0],[b-a,9.5,11.5],rotation=90,top_depth=7.5)
block("west","wall",[-39,44,0],[22,9.5,11.5],rotation=90,top_depth=7.5)
block("east","arrow",[39,44,0],[22,9.5,11.5],rotation=90,top_depth=7.5,bays=3,arches=[[0,4.4,3.8]],roof=[19,10,3],style="yingshan",windows=[2,6],rows=[1,1],face=-1,side_windows=0,floors=[3.5,3.5],openings=12)
block("arrow","arrow",[0,117.5,0],[39.5,22,12.6],windows=[4,12],annex=[25,7.6,7.8,5,2.6],openings=82,face=1,side_windows=4,rows=[3,1],floors=[7.8,2.8],roof=[40,16,7.1])
block("bridge","bridge",[0,148,0],[28,10,.38],rotation=90,ramp=4,arches=[])
block("hall","gate",[0,92,0],[16,10,1],roof=[19,11,3],floors=[4],bays=3)
for side in (-1,1):
    block("wing"+str(side),"gate",[side*14,84,0],[11,7,1],roof=[13,9,2],rotation=90,floors=[3],bays=3)
district=dict(seed=73,years=[1439,1915],river=[148,28,1.3],arcs=[[s,19,78,20,39.5,9.5,7.5,11.5] for s in (-1,1)],
              roads=[[0,3,7,86],[29,44,60,7],[58,87,7,87],[29,130,65,7],[0,199,8,66]],
              blocks=[[x,y,n,1400,1950] for x in (-151,75) for y,n in ((-72,20),(17,35),(185,20))])
base=dict(quality="standard",year=1439,period="1439年结构示意",evidence="街巷及形制仅供技术演示，制作时填写本片已核实的史料",camera=[[1,[0,76,10],272,34,38,38]])
# 切镜跨过路程，不在两个不相邻的空间采样之间插值。
route=[[1,0,-26,.032],[326,0,-10,.032],[327,0,-2,.032],[367,0,0,.032],[383,0,.8,.032],
       [384,0,42.9,.032],[395,.15,43.48,.032],[403,.47,43.85,.032],[412,1,44,.032],
       [413,43,44,.032],[418,43.3,44,.032],[436,44.38,44,.032],[437,56.9,44,.032],[444,57.35,44.1,.032],[450,57.7,44.36,.032],[456,57.83,44.74,.032],[457,58,115,.032],[472,58,116,.032]]
views=[
 [1,74,[[139,254,162],[120,222,188]],[0,76,10],38],
 [75,175,[[26,77,190],[5,65,169]],[0,61,0],36],
 [176,244,[[91,63,29],[77,51,15]],[39,44,9],37],
 [245,326,[[29,184,67],[20,173,49]],[0,144,1],40],
 [327,383,[[1.94,8,2.35],[1.7,8,2.25]],"track",22],
 [384,412,[[1,-12,15],[3,-9,12]],"track",32],
 [413,436,[[8,-6,4.5],[8,-7,5]],"track",31],
 [437,456,[[1,-10,15],[1,-9,15]],"track",31],
 [457,472,[[10,-12,10],[24,-24,30]],"track",31]]
motion=dict(base,frames=472,preview_start=359,traffic=dict(vehicle="horse_cart",years=[1400,1910],path=route,deck=.032,partial=["south","east"],cuts=[327,384,413,437,457],directions=[[2,2,1],[6,1,1],[9,1,1],[12,1,1],[16,2,1]]),views=views,
            inspect=[["东券",176,244,[43.75,44,2],[43.75,46.2,2]],["车道",245,326,[0,148,.38],[5,148,.38]]])
side=dict(base,frames=30,traffic=dict(vehicle="horse_cart",years=[1400,1910],path=[[1,0,16,.032],[30,0,17.45,.032]],deck=.032,directions=[[0,2,1]]),views=[[1,30,[[ -10,5,3.2],[-10,4,2.7]],"track",31]])
side["rig_sample"]=15
def passage(name,frames,start,end,axis,eye):
    return dict(base,frames=frames,traffic=dict(vehicle="horse_cart",years=[1400,1910],deck=.032,
        path=[[1,*start,.032],[frames,*end,.032]],directions=[[0,axis,1]],passages=[name]),
        views=[[1,frames,[eye,eye],"track",22]])
south_run=passage("south",451,(0,-19),(0,16.5),2,(1.86,8.4,2.45))
east_run=passage("east",241,(28,44),(47,44),1,(8.4,-1.68,2.45))
east=dict(base,frames=1,camera=[[1,[39,44,11],46,16,102,40]])
phases=dict(base,frames=36,year=1915,period="1915拆建过程示意",evidence="分期与照片转场为演示，制作时填写已核实的史料及照片许可",
            phases=[["west",1,14,[0,0,72],"remove"],["east",8,24,[30,0,65],"remove"]],
            works=[["rail",1915,0,44,160,.05,14,36]],camera=[[1,[2,44,2],151,46,161,35]])
cut=dict(base,frames=18,cuts=[["south",[1,0,0],0]],phases=[["south",1,18,[0,0,4],"explode"]],
         camera=[[1,[0,0,13],57,19,121,41]])
detail=dict(base,frames=1,camera=[[1,[0,112,16],72,19,143,41]])
overlay=dict(base,frames=32,year=1750,period="1750年对位技术示意",map_transition=[2,20],map_scale=213,
             views=[[1,20,[[0,74,240],[0,74,240]],[0,74,0],40],[21,32,[[0,73,240],[65,-86,205]],[0,74,0],40]])
if __name__=="__main__":
    print(json.dumps(dict(parts=parts,district=district,shots=dict(south_run=south_run,east_run=east_run,overlay=overlay,east=east,side=side,detail=detail,route=motion,phases=phases,cut=cut,wide=dict(base,frames=1))),ensure_ascii=False,indent=2))
