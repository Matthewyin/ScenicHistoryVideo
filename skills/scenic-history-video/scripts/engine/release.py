"""两端共用的脱敏单据与批准原文核对。"""
import re
from .common import approval,local,need,key,read,config


def license_scope(doc,actual,cfg):
    record=doc.get("license_record",{})
    need(isinstance(record,dict) and record.get("slug")==cfg["slug"] and record.get("shot")==actual["shot"]
         and record.get("commercial") is True and record.get("sha256")==actual["sha256"]
         and re.fullmatch("[a-f0-9]{64}",doc.get("evidence_sha256",""))
         and re.fullmatch("[A-Za-z0-9_-]{6,100}",record.get("reference",""))
         and not re.search("mock|test|example|todo|unknown|pending|^0+$",record["reference"],re.I),"授权与本片、原件或用途不符")


def check_use(shot):
    identity=shot["flow_identity"]
    receipt_path=f"reviews/release-{shot['id']}.json"
    need(local(receipt_path).is_file(),"缺少原单脱敏副本")
    doc=read(receipt_path)
    need(key(doc)==identity["receipt"] and identity["history"]==key(shot["history"]),"原单、凭证或历史信息变更")
    legacy=identity.get("legacy")
    if legacy:
        actual=doc["actual"]
        license_scope(doc,actual,config())
        need(doc["history"]==shot["history"] and actual["rights"] is True and actual["approved"] is True
             and actual["dispute"] is False and doc.get("evidence_sha256") and doc.get("license_record")
             and all(actual[k]==doc["expected"][k] for k in ("shot","period","direction","facts","model","source","frame","sha256","rights"))
             and all(actual[k]==shot["history"][k] for k in ("period","direction","facts")),"旧档来源或使用范围不符")
        scope="flow-legacy-"+shot["id"]
    else:
        actual=doc
        need(doc.get("order") and doc.get("account") and doc.get("profile") and doc.get("project")
             and doc.get("media_id") and doc.get("model") and doc.get("history")==key(shot["history"])
             and (shot["kind"]!="video" or re.fullmatch("[0-9a-f]{64}",doc.get("frame") or "")),"生成物原单或首帧证据不完整")
        if doc.get("version")=="0.121.0":
            need(doc.get("purpose")=="production" and doc["state"]=="done" and doc["order"]==doc["media_id"]
                 and doc["catalog"]["project_id"]==doc["project"] and doc["catalog"]["media_id"]==doc["media_id"]
                 and doc["before"]-doc["after"]==doc["spent"]<=doc["max_credits"],"非生产原单或目录不符")
            if shot["kind"]=="video":
                need(doc["frame_id"] and doc["server"]["request"]["mode"]=="i2v" and
                     doc["server"]["quoted_credits"]==doc["spent"] and
                     doc["server"].get("project_id",doc["project"])==doc["project"] and
                     doc["server"].get("initial_frame",doc["frame_id"])==doc["frame_id"],"首帧或计费记录冲突")
            else:
                need((doc["server"].get("project_id")==doc["project"] or doc["catalog"].get("model")=="BELUGA_THINKING_MED") and doc["model"]=="nano-3","静图记录冲突")
        elif shot["kind"]=="video":
            need(doc.get("state")=="done" and doc.get("frame_id") and doc.get("server")==
                 {"project_id":doc["project"],"initial_frame":doc["frame_id"]} and doc["order"]==doc["media_id"],
                 "视频原单未核实服务端项目及首帧")
        scope="flow-use-"+identity["job"]
    need(identity["shot"]==shot["id"] and actual["shot"]==shot["id"] and actual["sha256"]==identity["sha256"],"使用对象变化")
    approval(scope,doc)
    return [receipt_path]+[f"reviews/{scope}-{role}.{ext}" for role in ("independent","user") for ext in ("md","json")]
