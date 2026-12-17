// JLCEDA Pro CLI invoke body. Only called on a new disposable project copy.
const { schematicName, pageName, pageId, objects, edits } = __CLI__.args;
let project;
for (let attempt = 0; attempt < 50; attempt++) {
    project = await eda.dmt_Project.getCurrentProjectInfo();
    if (project?.data?.some(b => b.schematic?.name === schematicName)) break;
    await new Promise(resolve => setTimeout(resolve, 250));
}
if (!project?.data) throw Error("Project not loaded");
const pages = project.data.filter(b => b.schematic?.name === schematicName)
    .flatMap(b => b.schematic.page).filter(p => p.name === pageName);
if (pages.length !== 1 || pages[0].uuid !== pageId) throw Error("Page identity mismatch");
const tab = await eda.dmt_EditorControl.openDocument(pageId);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 15000))
    throw Error("Target schematic not ready");
const target = { projectId: project.uuid, schematicName, pageName };
const source = eda.sch_SourcePrimitiveComponent;
async function read(id) {
    const r = await source.get({ ...target, primitiveId: id });
    if (!r.ok || r.value.primitiveId !== id) throw Error("Read failed for " + id);
    return r.value;
}
for (const [id, expected] of Object.entries(objects)) {
    if ((await read(id)).designator !== expected) throw Error("Unexpected designator " + id);
}
for (const [primitiveId, designator] of Object.entries(edits)) {
    if (!Object.hasOwn(objects, primitiveId)) throw Error("Unbound component");
    const r = await source.update({ ...target, primitiveId, designator });
    if (!r.ok || r.value.designator !== designator) throw Error(JSON.stringify(r));
}
let disk = null, sync = null;
if (Object.keys(edits).length) {
    disk = await eda.sch_SourceDocument.waitForPersistReady({projectId:project.uuid,timeoutMs:20000});
    if (!disk.ok || disk.value.notApplicable || disk.value.pendingDocs?.length)
        throw Error("Persistence " + JSON.stringify(disk));
    sync = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:20000});
    if (!sync.ok) throw Error("Consistency " + JSON.stringify(sync));
}
const parts = {};
for (const id of Object.keys(objects)) {
    const x = await read(id);
    if (x.designator !== (edits[id] ?? objects[id])) throw Error("Source verification failed");
    parts[id] = { designator:x.designator, device:x.properties.Device, symbol:x.properties.Symbol,
                  footprint:x.properties.Footprint, x:x.x, y:x.y, rotation:x.rotation, mirror:x.mirror };
}
const net = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA"));
const bom = await eda.sch_ManufactureData.getBomFile("review", "csv");
if (!bom || !bom.size) throw Error("Empty BOM");
return {pageId,parts,net,bom:await bom.text(),disk,sync};
