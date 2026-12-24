from rigsystem import proxy, rig_utils
cmds = proxy.cmds

offsetFrame = 0.1

def getOrCreatePivot(ctrl):
    ctrl = proxy.node(ctrl)
    if ctrl.name().endswith("_pivot_control"):
        raise ValueError("A pivot cannot have its own pivot.")

    name = ctrl.name()[:-len("_control")] + "_pivot_control"
    if cmds.objExists(name):
        return proxy.node(name)

    pivot = proxy.create(
        "transform",
        name=name,
        parent=ctrl.getParent(),
        suffix=False)
    pivot.offsetParentMatrix.set(ctrl.offsetParentMatrix.get())    

    h = rig_utils.curve.makeCurve(pivot,"axis")
    cmds.matchTransform(h, pivot)
    rig_utils.lockTRS(pivot, t=False, r=False, s=True, v=False)

    rig_utils.curve.makeFromCurve(pivot, h)
    for sh in pivot.getShapes():
        sh.lineWidth.set(2)
        sh.overrideColor.set(20) # pink
    cmds.delete(h)
    return pivot

def activatePivot(ctrl):
    ctrl = proxy.node(ctrl)
    pivot = getOrCreatePivot(ctrl)

    pivot.v.set(True)
    if cmds.objExists(pivot+"_multMatrix"):
        mult = proxy.node(pivot+"_multMatrix")
    else:
        mult = proxy.create("multMatrix", name=pivot)
        pivot.matrix >> mult.matrixIn[0]
        pivot.offsetParentMatrix >> mult.matrixIn[1]

    if not cmds.isConnected(mult.matrixSum, ctrl.offsetParentMatrix):
        m = cmds.xform(ctrl, q=True, ws=True, m=True)
        mult.matrixSum >> ctrl.offsetParentMatrix
        cmds.xform(ctrl,ws=True, m=m)

    cmds.select(pivot)

def editPivot(ctrl):
    ctrl = proxy.node(ctrl)
    pivot = getOrCreatePivot(ctrl)

    isAutoKeyPressed = cmds.autoKeyframe(q=True, state=True)
    currentFrame = cmds.currentTime(q=True)

    if isAutoKeyPressed:
        cmds.currentTime(currentFrame-offsetFrame, edit=True)
        cmds.setKeyframe([ctrl+".translate", ctrl+".rotate"])
        cmds.setKeyframe([pivot+".translate", pivot+".rotate"])
        cmds.currentTime(currentFrame, edit=True)

    m = cmds.xform(ctrl, q=True, ws=True, m=True)
    ctrl.offsetParentMatrix.disconnect(outputs=False)
    cmds.xform(ctrl,ws=True, m=m)

    if isAutoKeyPressed:
        cmds.setKeyframe([ctrl+".translate", ctrl+".rotate"])
        cmds.setKeyframe([pivot+".translate", pivot+".rotate"])

    pivot.v.set(True)
    cmds.select(pivot)

def resetPivot(ctrl):
    ctrl = proxy.node(ctrl)
    pivot = getOrCreatePivot(ctrl)
    pivot.v.set(False)

    isAutoKeyPressed = cmds.autoKeyframe(q=True, state=True)
    currentFrame = cmds.currentTime(q=True)

    if isAutoKeyPressed:
        cmds.currentTime(currentFrame-offsetFrame, edit=True)
        cmds.setKeyframe([ctrl+".translate", ctrl+".rotate"])
        cmds.setKeyframe([pivot+".translate", pivot+".rotate"])
        cmds.currentTime(currentFrame, edit=True)

    m = cmds.xform(ctrl, q=True, ws=True, m=True)
    pivot.t.set([0,0,0])
    pivot.r.set([0,0,0])
    cmds.xform(ctrl,ws=True, m=m)
    cmds.select(ctrl)

#ctrl = cmds.ls(sl=True, type="transform")[0]

#editPivot(ctrl)
#activatePivot(ctrl)
#resetPivot(ctrl)
