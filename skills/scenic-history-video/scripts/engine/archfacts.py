"""建筑量值按对象、部位、量纲及计数范围核对。不能判定的量值退回二审。"""
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata
from .common import need

DIGITS = str.maketrans("零〇一二两三四五六七八九壹贰叁肆伍陆柒捌玖拾佰仟萬兩個層點", "001223456789123456789十百千万两个层点")
TEN = {"十":10,"百":100,"千":1000,"万":10000}
UNITS = {"公尺":"米","米": "米","厘米":"厘米","公分":"厘米","毫米":"毫米","千米":"千米","公里":"千米",
         "cm":"厘米","mm":"毫米","m":"米","km":"千米","平方公尺":"平方米","平方米":"平方米"}
MEASURE = re.compile(r"([0-9十百千万]+(?:[点.][0-9]+)?|半)(多|余|来)?("
                     + "|".join(sorted(UNITS,key=len,reverse=True))
                     + r"|丈|尺|寸|分(?!钟)|个|座|间|开间|层|级|重|排|列|扇|孔|洞|道|根|枚|攒|朵|跳|踩|步|架|面|年|处|块|组|条|对|栋|幢|眼|件|套|斗口|举|倍)?(半)?")
AXIS = re.compile("直径|半径|面阔|进深|通高|宽度?|高度?|长度?|深度?|厚度?|柱径|间距|跨度")
NOUN = re.compile("箭窗|小窗|窗洞|窗户|窗孔|窗|箭孔|门洞|券洞|台阶|门楼|门窗|路灯|石狮子|木桩|栏杆|廊柱|屋檐|石柱|檐角|门钉|大柱|石墩|城砖|砖块|檩条|栏板|桥墩|牌楼|瓦垄|城门|大门|柱网|柱子|檐柱|立柱|柱|台基|塔身|塔刹|塔基|塔尖|白塔|梁架|横梁|斗栱|斗拱|屋脊|屋顶|瓦面|箭楼|城楼|城墙|墙身|砖墙|桥洞|石阶|门扇|墙|门|梁")
ALIASES = {"windows":"箭窗","columns":"柱网","base":"台基","body":"塔身","spire":"塔刹","brackets":"斗栱",
           "beams":"梁架","tiles":"瓦面","小窗":"箭窗","窗户":"箭窗","窗":"箭窗","窗孔":"箭窗",
           "箭孔":"箭窗","窗洞":"箭窗","斗拱":"斗栱","柱子":"柱网","柱":"柱网","立柱":"柱网",
           "横梁":"梁架","塔基":"台基","砖墙":"城墙","墙":"城墙","墙身":"城墙"}
FACE = re.compile("正面|前面|背面|后面|东面|西面|南面|北面|侧面")


def number(raw):
    if raw=="半":
        return Decimal("0.5")
    whole,_,fraction = raw.replace("点",".").partition(".")
    total = section = 0
    digits = ""
    last = 10000
    for c in whole:
        if c.isdigit():
            digits += c
            continue
        step = TEN[c]
        if step==10000:
            need(not total and (digits or section),"万位写法不明")
            total = (section+int(digits or 0))*step
            section,last = 0,10000
        else:
            need(step<last and (digits or step==10 and not section),"请核对中文数词")
            section += int(digits or 1)*step
            last = step
        digits = ""
    need(not digits or last==10000 or int(digits)<last,"中文数词位序异常")
    return Decimal(str(total+section+int(digits or 0))+"."+(fraction or "0"))


def facade(f):
    side = f.get("face")
    names = {"正面":-1,"前面":-1,"背面":1,"后面":1}
    labels = {names.get(t,t) for t in FACE.findall(f["claim"])}
    need(len(labels)<=1,"同条事实含多个立面，请拆分")
    if side is None:
        return next(iter(labels),None)
    side = names.get(side,side)
    need((type(side) is int and side in (-1,1) or side in ("东面","西面","南面","北面","侧面"))
         and (not labels or side in labels),"立面声明与事实不一致")
    return side


OPENINGS = ("孔","个","扇","洞")
PER = re.compile(r"(?:每|各)(层|排|列|面|间|侧|个|扇)")
DISTRIBUTE = re.compile(r"各|均|都|分别")
TOTAL = re.compile(r"共|合计|总计|总数|总量|总有|合为|合起来|加起来|^计$")


def window_scope(gap,previous):
    # 只在紧邻、同对象的层数与孔数之间展开省略的“每层”，不借用模型或另一条事实。
    row = previous and previous[0]=="箭窗" and not previous[1] and not previous[2] and previous[4] in ("层","排")
    link = re.sub(r"[,;:、()\s]", "", gap)
    per = PER.search(link)
    scope = per[1] if per else ""
    total = TOTAL.search(link)
    spread = DISTRIBUTE.search(link)
    error = "口播或摘记的箭窗计数范围不明，请核实后写明每层或合计"
    need(not re.search(r"[上下顶底首](?:层|排)|左右|两侧",link),error)
    if row and previous[3]==2:
        link = link.removeprefix("上下")
    if not scope and total:
        need(not spread,error)
        return "",False
    if not scope and not spread:
        need(not row and "上下" not in link,error)
        return "",False
    linked = row and re.fullmatch(
        r"(?:箭窗|小窗|窗洞|窗孔|箭孔|窗户|窗|每层|每排|各层|各排|各自?|均|都|分别|[有开设为是见留计共的]|约(?=有?$))+",link)
    if not scope:
        need(linked,error)
        scope = previous[4]
    if linked:
        need(scope==previous[4],error)
    return scope,bool(linked and not previous[-1])


def quantities(sentence, f, *, totals=False):
    raw = unicodedata.normalize("NFKC",sentence)
    raw = re.sub(r"每[一1](?=层|排|列|面|间|侧|个|扇)", "每",raw.replace("一共","共"))
    raw = re.sub(r"同一个(?=正面|背面|立面)|[这那]一(?:排|层|面|扇|处|座|根|间|个)|一个接一个|一眼|一步步|一步一步|一面(?=看|听|走)|一处处|一间间|一重重|一层层|一排排|一扇扇|一个(?=故事|问题|办法|念头|细节|角度|说法|地方|原因|疑问|转身|传说)", " ",raw)
    raw = re.sub(r"(?<=[0-9零〇一二两三四五六七八九十百千万])\s+(?=\S)", "",raw)
    default = ALIASES.get(f.get("component"),f["detail"])
    subject = default
    result = []
    end = 0
    previous = None
    for clause in re.finditer(r"[^,。!?;、:\n]+",raw):
        line = clause[0]
        words = line.translate(DIGITS)
        prev = 0
        for m in MEASURE.finditer(words):
            digits,about,unit,half = m.groups()
            before = line[prev:m.start()]
            after = line[m.end():]
            if not unit:
                if not re.search(r"\d",line[m.start():m.end()]) and after.startswith(("边","旁","下","样","起","次","点儿","般","侧","番","旦","直","眼","定","些","看","会","天","回","到")):
                    continue
                if default=="箭窗" and re.search(r"(共|各|均|每层|每排)$",before):
                    raise ValueError("口播或摘记的箭窗数量缺量词，请核实")
                if not re.search(r"\d",line[m.start():m.end()]) and not re.search(r"(共计|总数|合计|数量|共有|足有|数出|多达|有|达|高|宽|长|深|厚|为|是)$",before):
                    continue
                unit = "无单位"
            if digits=="1" and unit in ("步","眼","面","处") and not re.search("共|有|计",before):
                continue
            if unit=="个" and digits=="1" and after.startswith(("接","个")):
                continue
            gap = raw[end:clause.start()+m.start()]
            subjects = NOUN.findall(gap if default=="箭窗" else before)
            nxt = NOUN.match(after)
            if not nxt and unit=="个" and after and not re.match("[吗呢吧啊了的在就又还都和是才]",after):
                subject = after[:3]
            elif nxt or subjects:
                name = nxt.group() if nxt else subjects[-1]
                subject = ALIASES.get(name,name)
            axis = AXIS.findall(before)
            suffix = AXIS.match(after)
            prop = axis[-1] if axis else suffix.group() if suffix else ""
            if prop in ("高度","宽度","长度","深度","厚度"):
                prop = prop[0]
            per = PER.search(before)
            scope = per[1] if per else ""
            multiply = False
            if subject=="箭窗" and unit in ("层","排"):
                need(not before.endswith("第"),"口播或摘记的分层编号须单独核实")
            if subject=="箭窗" and unit in OPENINGS:
                scope,multiply = window_scope(gap,previous)
            prefix = re.search(r"(大约|约有|约|将近|接近|超过|不足|至少|至多)$",before)
            if prefix:
                about = "约" if "约" in prefix[0] else prefix[0]
            value = number(digits) + (Decimal(".5") if half else 0)
            item = (subject,prop,scope,value,UNITS.get(unit,unit),about or "")
            result.append(item)
            if totals and multiply and not about and not prop:
                result.append((subject,prop,"",previous[3]*value,unit,""))
            previous = item
            end = clause.start()+m.end()
            prev = m.end()
    return result


def check_words(f,sentence):
    spoken = quantities(sentence,f)
    if not spoken:
        return
    known = quantities(f["claim"],f,totals=True)
    if f.get("component")=="windows":
        measures(f,known)
        need(all(item[0]=="箭窗" for item in spoken if item[4] in OPENINGS),"口播数量与箭窗对象不符")
    need(f["verified"] and f["edition"]=="底本" and
         all(item in known or item[-1]=="约" and (*item[:-1],"") in known for item in spoken),
         "口播量值、对象、单位或计数范围未获对应事实支持")
    if FACE.search(sentence):
        need(facade({"claim":sentence})==facade(f),"口播量值与立面不符")


def measures(f,known=None):
    if f.get("component")=="windows":
        facade(f)
    if known is None:
        known = quantities(f["claim"],f,totals=True)
    values = dict(f.get("measurements",{}))
    for obj,axis,per,value,unit,about in known:
        if about or obj!=ALIASES.get(f.get("component"),f["detail"]):
            continue
        field = None
        if unit==f.get("source_unit") and unit not in ("米","m") and f.get("conversion"):
            conversion = f["conversion"]
            value *= Decimal(str(conversion["metres_per_unit"]))
            if "places" in conversion:
                places = conversion["places"]
                need(type(places) is int and 0<=places<=9,"换算保留小数位无效")
                value = value.quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP)
            unit = "米"
        if obj=="箭窗":
            if unit in ("层","排") and not per:
                field = "grid.0"
            elif unit=="列" or per in ("层","排") and unit in OPENINGS:
                field = "grid.1"
            elif not per and unit in OPENINGS:
                field = "openings"
        if obj=="柱网" and unit in ("间","开间"):
            field = "bays.1" if axis in ("深","进深") else "bays.0"
        if obj=="柱网" and unit=="米":
            field = {"宽":"size.0","面阔":"size.0","深":"size.1","进深":"size.1","高":"size.2","半径":"radius"}.get(axis)
        if obj in ("台基","梁架","斗栱") and unit=="米" and axis=="高":
            field = "height"
        if field:
            need(field not in values or Decimal(str(values[field]))==value,"同一事实的量值互相矛盾")
            values[field] = value
    return values


def match_model(card,group,part,others):
    chosen = card["facts"][part["fact"]]
    side = facade(chosen)
    if group=="windows":
        face = part["grid"][2]
        # 方位名须明示与模型局部轴的对应关系，不从镜头朝向反推。
        if isinstance(side,str):
            need(card.get("facades",{}).get(side)==face,"请标明方位与模型正背面的对应关系")
        else:
            need(side is None or side==face,"箭窗模型与事实立面不符")
            side = face
    for f in others:
        same = f["component"]==group if "component" in f else f["detail"]==chosen["detail"]
        if f is not chosen and (not same or not f["verified"] or f["grade"] not in ("A","B") or f["grade"]>chosen["grade"]):
            continue
        other_side = facade(f)
        if side is not None and other_side is not None and side!=other_side:
            mapping = card.get("facades",{})
            left,right = mapping.get(side,side),mapping.get(other_side,other_side)
            need(type(left)==type(right),"请核清同构件方位与正背面")
            if left!=right:
                continue
        values = measures(f)
        if not values and f["grade"]<chosen["grade"] and f.get("parameters"):
            need(f["parameters"]==chosen["parameters"],"高等级同部位参数冲突，请明确量值范围")
        for path,amount in values.items():
            current = part
            for field in path.split("."):
                if isinstance(current,list):
                    need(field.isdecimal() and int(field)<len(current),"构件量值下标无效")
                    current = current[int(field)]
                else:
                    need(isinstance(current,dict) and field in current,"事实参数未对应建模字段")
                    current = current[field]
            need(type(current) in (int,float) and Decimal(str(current))==Decimal(str(amount)),
                 f"{group}.{path} 与同单体同分期同立面证据冲突")


def layout(f):
    # 只带入首图可见的布局，不把整条原件摘要、研究备注发给生成端。
    terms = []
    for clause in re.split(r"[，,。；;]",unicodedata.normalize("NFKC",f["claim"])):
        if re.fullmatch(r"[、:()正前背后东西南北侧面上下左右每各自共计合总均都分别实测排列层孔个扇窗箭开有为见设留道间座根零〇一二两三四五六七八九十百千万0-9 ]+",clause) and MEASURE.search(clause.translate(DIGITS)):
            terms.append(clause)
    visible = "，".join(terms)
    check_words(f,visible)
    return visible
