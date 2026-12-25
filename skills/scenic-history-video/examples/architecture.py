"""只生成隔离测试配置，所有年代、尺寸、引文与事实号均为虚构。"""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from engine.common import key


def sample():
    gate = dict(base=dict(height=1.5,margin=1.1), columns=dict(size=[12,6,4.6],bays=[3,1],radius=.23),
                beams=dict(height=.46,purlin=.107), brackets=dict(height=.78,span=1.38),
                tiles=dict(style="歇山",method="举架",steps=[4,6,8],corner=.45,overhang=1.2,**{"break":1}),
                windows=dict(grid=[2,6,-1],openings=12))
    tower = dict(base=dict(profile=[[3.6,0],[3.6,.5],[3.2,.7],[3.2,1.9],[3.4,2],[3.4,2.4]],bands=[[3.65,.43],[3.48,2]]),
                 body=dict(profile=[[2.6,0],[2.6,.28],[2.25,.45],[2.45,1.1],[2.67,2.4],[2.64,3.15],[2.41,3.85],[1.97,4.37],[1.1,4.79],[.8,4.9]],bands=[[2.68,.16]]),
                 spire=dict(profile=[[.86,0],[.86,.28],[.67,.35],[.31,3.35],[1.03,3.47],[1,3.69],[.29,3.9],[.38,4.23],[.08,4.67]],
                            bands=[[.82-.048*i,.58+.31*i] for i in range(9)]))
    cards = {}
    shots = {}
    for name,system,model in (("城门箭楼","清",gate),("白塔","塔",tower)):
        short = "gate" if system=="清" else "tower"
        desc = dict(base="台基",columns="柱网",beams="梁架",brackets="斗栱",tiles="瓦面",windows="箭窗",body="塔身",spire="塔刹")
        facts = {}
        for i,(component,params) in enumerate(model.items(),1):
            fid = short.upper()+str(i)
            facts[fid] = dict(detail=desc[component],component=component,parameters=key(params),source="虚构单体图纸",locator="隔离图版"+str(i),
                              grade="B",kind="同期图纸",edition="底本",verified=True,claim=desc[component]+"轮廓可辨")
            params["fact"] = fid
        if system=="清":
            facts["GATE6"].update(function="从墙内向外观察",story="沿墙面找守望者的视线")
        card = dict(name=name,period="清末1900年",years=[1899,1901],system=system,facts=facts,
                    built=None,repairs=[],surviving=[],scale="比例",unit="相对单位",model=model,
                    structure="歇山木构箭楼" if system=="清" else "覆钵形砖石白塔",test_only=True,
                    exclude=["宋式铺作","现代灯杆"] if system=="清" else ["木构斗栱","琉璃瓦顶"])
        cards[short] = card
        for j,lod in enumerate(["远","中","近","近"] if system=="清" else ["远","中","近"]):
            seq = short+str(j)
            camera = [[1,[0,0,5 if j!=3 else 7.7],([40,30,26,32] if system=="清" else [36,26,22])[j],18,157,42]]
            if system=="塔":
                camera[0][1][2]=6
                if j==0:
                    camera[0][2]=32
            shots[seq]=dict(custom="architecture",building=short,card_hash=key(card),at=[0,0,0],rotation=0,lod=lod,
                            quality="standard",year=1900,period=card["period"],evidence=list(facts),frames=1,camera=camera)
            shots[seq]["inspect"] = ([["body",1,1,[0,-2.57,4.8],[.65,-2.6,4.8]]] if system=="塔" else
                                     [["tiles",1,1,[0,-4.2,7.34],[.8,-4.2,7.34]]])
            if system=="塔":
                shots[seq]["changes"]={"floor":{"material":"win_dark"}}
            if j==3:
                shots[seq].update(frames=18,explode=[[1+i*2,2+i*2] for i in range(8)],gap=1.5)
                s = shots[seq]
                s["inspect"] = []
                for i,(name,pt) in enumerate(zip(["tiles","beams","brackets","columns"],
                    [[0,-4.2,7.34],[0,-3.18,7.1],[2,-3.59,6.6],[2,-3.12,4.1]])):
                    x,y,z = pt
                    z += (4-i)*s["gap"]
                    for frame in (s["explode"][i][1],s["explode"][7-i][0]):
                        s["inspect"].append([name,frame,frame,[x,y,z],[x+.44,y,z]])
    return dict(slug="scenic-demo-architecture",fixture=True,director=True,architecture=cards,shots=[],
                sandbox=dict(parts=[dict(id="floor",kind="ground",material="brick_dark",size=[600,600,.2],years=[1800,2000])],shots=shots))


if __name__=="__main__":
    print(json.dumps(sample(),ensure_ascii=False,indent=2))
