"""输出独立演示的场景配置，技术剖面与地层不代表具体遗址。"""
import copy
import json
import sys
from district import base,parts,district,overlay,detail


def scene(name):
    pieces=copy.deepcopy(parts)
    site=copy.deepcopy(district)
    shot=dict(detail,quality="fine")
    spec=dict(parts=pieces,district=site)
    if name=="overlay":
        shot=overlay
        spec["ground"]=dict(file="synthetic.png",width=1024,height=1024,MPP=.25,X0_PX=512,Y_WALL_PX=808,Y_WALL_WORLD=0,
                            ties=[[512,808,0,0],[668,632,39,44],[512,338,0,117.5],[512,216,0,148]],holdout=[[512,160,0,162],[512,272,0,134]])
    elif name=="evolution":
        site["years"]=[1900,1980]
        for p in pieces:
            p["years"]=[1900,1980]
        south=pieces[0]
        pieces.append(dict(south,id="tower",at=[0,0,12.36],size=[39.8,26.6,.1],arches=[]))
        south["kind"]="wall"
        actions=[["west",1,10,[-175,0,30],"remove"],["east",3,15,[160,0,35],"remove"],
                 ["tower",31,42,[0,-200,70],"remove"],["south",47,56,[0,-200,25],"remove"]]
        for i,part in enumerate([p for p in pieces if p["id"].startswith("wall")]):
            actions.append([part["id"],3+i,16+i,[part["at"][0]*5,0,24],"remove"])
        for part in ["wing1","wing-1","hall"]:
            actions.append([part,42,46,[140,0,30],"remove"])
        for part in ("flank1","flank-1"):
            actions.append([part,55,64,[0,-180,24],"remove"])
        shot=dict(base,frames=88,year=1980,period="1915至1980分期示意",evidence="铁路撤建与高架仅示技术，不指认立交细节",
                  demolish=1,phases=actions,works=[["rail",1915,0,44,158,.05,14,27,59,68],["flyover",1980,0,26,170,8,72,88]],
                  views=[[1,88,[[50,-137,175],[108,-130,138]],[0,57,3],34]])
    elif name=="section":
        pieces=[dict(id="base",kind="vault",size=[32,12,10],at=[0,0,0],opening=[6,4]),
                dict(id="top",kind="roof",size=[31,13,3],roof=[31,13,4],at=[0,0,16]),
                dict(id="beam",kind="ground",size=[28,9,.65],material="wood_gate",at=[0,0,16]),
                dict(id="cutbed",kind="ground",size=[47,19,8],material="brick_dark",at=[0,0,-.18])]
        for i,x in enumerate((-11,-4,4,11)):
            pieces.append(dict(id="column"+str(i),kind="ground",size=[.7,.7,5.4],material="red",at=[x,-3,15.4]))
        for p in pieces:
            p["years"]=[2000,2000]
        spec=dict(parts=pieces)
        shot=dict(base,year=2000,period="2000技术样例，非历史复原",evidence="人工构造剖面，仅验证算法",
                  subsurface_source="独立技术样例，人工设定地下标高，无遗址主张",frames=24,
                  cuts=[["base",[1,0,0],.06],["cutbed",[0,-1,0],-1]],
                  phases=[["top",2,11,[0,0,9],"explode"],["beam",6,15,[0,0,4],"explode"],
                          ["column3",9,16,[4,-3,0],"explode"]],
                  works=[["tunnel",2000,0,-5,46,-6,12,23]],views=[[1,24,[[46,-47,17],[35,-52,13]],[0,0,8],40]])
    elif name!="fine":
        raise ValueError("未知示例")
    spec["shots"]={name:shot}
    return dict(sandbox=spec)


if __name__=="__main__":
    print(json.dumps(scene(sys.argv[1]),ensure_ascii=False))
