import json

import maya.api.OpenMaya as om
import maya.mel as mel

from rigsystem import proxy, rig_utils
from rigsystem.rig_utils.general import makeSurfaceTransform
from rigsystem.rig_utils.moduleInfo import getModuleInfo

cmds = proxy.cmds

TR_CHANNELS = ["tx", "ty", "tz", "rx", "ry", "rz"]
BAKE_LOCATOR_SUFFIX = "_bake_locator_control"


def makeBakeLocator(ctrl):
    """Create a world-space bake locator linked to the source control."""
    ctrl = proxy.node(ctrl)
    base = ctrl.localName().removesuffix("_control")
    name = base + BAKE_LOCATOR_SUFFIX
    index = 1
    while cmds.objExists(name):
        name = f"{base}{index}{BAKE_LOCATOR_SUFFIX}"
        index += 1

    locator = proxy.create("transform", name=name, suffix=False)
    cmds.matchTransform(locator, ctrl, position=True, rotation=True)

    curve = rig_utils.curve.makeCurve(locator, "axis")
    cmds.matchTransform(curve, locator)
    rig_utils.lockTRS(locator, t=False, r=False, s=True, v=False)
    rig_utils.curve.makeFromCurve(locator, curve)
    for shape in locator.getShapes():
        shape.lineWidth.set(2)
        shape.overrideColor.set(20)

    cmds.delete(curve)
    locator.addAttr(ln="bakeSource", at="message")
    ctrl.message >> locator.bakeSource
    cmds.select(locator)
    return locator


def bake(src, dest, startFrame=None, endFrame=None):
    """Bake within the source's keyed translation and rotation range using the current offset."""
    src = proxy.node(src)
    dest = proxy.node(dest)
    interval = bakeRange([src], startFrame, endFrame)
    if interval:
        return _bakeTransform(src, dest, *interval)


def bakeRange(controls, startFrame=None, endFrame=None, *, attributes=TR_CHANNELS, includeStatic=False):
    """Intersect the requested or playback range with the specified channels' keys."""
    if startFrame is None or endFrame is None:
        selected = getFrameRange() if not cmds.about(batch=True) else None
        if startFrame is None:
            startFrame = selected[0] if selected else cmds.playbackOptions(q=True, minTime=True)

        if endFrame is None:
            endFrame = selected[1] - 1 if selected else cmds.playbackOptions(q=True, maxTime=True)

    times = cmds.keyframe(controls, attribute=attributes, shape=False, q=True, timeChange=True)
    if not times:
        return (startFrame, endFrame) if includeStatic and startFrame <= endFrame else None

    startFrame = max(startFrame, min(times))
    endFrame = min(endFrame, max(times))
    if startFrame > endFrame:
        return

    return startFrame, endFrame


def _bakeTransform(src, dest, startFrame, endFrame):
    """Bake the source world pose with its current offset over an inclusive interval."""
    writable = [attr for attr in TR_CHANNELS if dest.attr(attr).get(settable=True)]
    if not writable:
        return

    # A temporary sibling evaluates in the destination's parent space.
    parent = dest.getParent(fullPath=True)
    target = proxy.node(cmds.createNode("transform", skipSelect=True, parent=parent))
    target.rotateOrder.set(dest.rotateOrder.get())
    cmds.matchTransform(target, dest, position=True, rotation=True)
    cmds.parentConstraint(src, target, mo=True)
    interval = (startFrame, endFrame)
    cmds.bakeResults(target, attribute=writable, time=interval, simulation=False)
    copied = cmds.copyKey(target, attribute=writable, time=interval)
    if copied:
        option = "merge" if startFrame == endFrame else "replace"
        cmds.pasteKey(dest, option=option, time=interval)

    cmds.delete(target)
    return interval if copied else None


def removeRedundantKeys(ctrls, *, interval=None, attributes=TR_CHANNELS):
    """Keep the endpoints of flat runs within the baked range."""
    curves = cmds.keyframe(ctrls, attribute=attributes, shape=False, q=True, name=True) or []
    for curve in set(curves):
        values = cmds.keyframe(curve, q=True, valueChange=True)
        if len(values) < 3:
            continue

        times = cmds.keyframe(curve, q=True, timeChange=True)
        incoming = cmds.keyTangent(curve, q=True, inAngle=True)
        outgoing = cmds.keyTangent(curve, q=True, outAngle=True)
        cuts = []
        for i in range(1, len(values) - 1):
            if interval and (times[i - 1] < interval[0] or times[i + 1] > interval[1]):
                continue

            if values[i - 1] != values[i] or values[i] != values[i + 1]:
                continue

            if outgoing[i - 1] or incoming[i] or outgoing[i] or incoming[i + 1]:
                continue

            cuts.append((i, i))

        if cuts:
            cmds.cutKey(curve, index=cuts, clear=True, animation="objects")


def bakeToDynamicParent(ctrl, target):
    """Transfer all keyed translation and rotation to a dynamic parent target."""
    from .dynamicParent import DynamicParent, keyAttributes

    ctrl = proxy.node(ctrl)
    target = proxy.node(target)
    dyn = DynamicParent(ctrl)
    if not dyn.getDynamicParentTransform() or ctrl == target or ctrl in target.getAllParents():
        return

    times = cmds.keyframe(ctrl, attribute=keyAttributes, shape=False, q=True, timeChange=True)
    if not times:
        return

    for attr in TR_CHANNELS:
        if not target.attr(attr).get(settable=True) and cmds.keyframe(ctrl.attr(attr), q=True, keyframeCount=True):
            cmds.warning(f"Cannot bake to {target}.{attr}")
            return

    if target.hasAttr("bakeSource"):
        pose = cmds.xform(target, q=True, ws=True, matrix=True)
        curves = cmds.listConnections([target] + target.getShapes(), source=True, destination=False, type="animCurve")
        if curves:
            cmds.cutKey(curves, clear=True)

        cmds.xform(target, ws=True, matrix=pose)

    interval = _bakeTransform(ctrl, target, min(times), max(times))
    if not interval:
        return

    if dyn.findTarget(target) == -1:
        dyn.addTarget(target)

    index = dyn.findTarget(target)
    if index == -1:
        return

    matrix = cmds.xform(ctrl, q=True, ws=True, matrix=True)
    cmds.cutKey(ctrl, attribute=keyAttributes, time=interval, clear=True, shape=False)
    ctrl.dynparent.set(index + 1)
    cmds.xform(ctrl, ws=True, matrix=matrix)

    if target.hasAttr("bakeSource"):
        cmds.select(target, replace=True)
        removeRedundantKeys([target])


def getFrameRange():
    """Return (startFrame, endFrame) from timeline slider, or None if range is invalid."""
    mayaPlayBackSlider = mel.eval('$tmpVar=$gPlayBackSlider')
    startFrame, endFrame = cmds.timeControl(mayaPlayBackSlider, q=True, ra=True)
    if endFrame - startFrame <= 1:
        return None
    return (startFrame, endFrame)


def getSpineControls(moduleInfo, prefix):
    """Return list of spine controls for the given prefix from module info."""
    controls = []
    idx = 1
    while moduleInfo.hasAttr(f"{prefix}{idx}"):
        controls.append(moduleInfo.getAttr(f"{prefix}{idx}").node)
        idx += 1
    return controls


def spine_bakeFKtoIK(object, startFrame=None, endFrame=None):
    """Bake spine animation from FK to IK over the given or selected timeline range."""
    if startFrame is None or endFrame is None:
        result = getFrameRange()
        if result is None:
            cmds.warning("spine_bakeFKtoIK: range must be selected on timeline to bake")
            return
        startFrame, endFrame = result

    moduleInfo = getModuleInfo(object)
    if not moduleInfo:
        return

    fixSurface = moduleInfo.getAttr("fix_surface").node
    params = json.loads(moduleInfo.getAttr("params"))
    ikParams = [param for _, param in params["ik"]]

    fkControls = getSpineControls(moduleInfo, "fk")
    fkControls.append(moduleInfo.getAttr("hip").node)

    ikControls = getSpineControls(moduleInfo, "ik")

    tmpMatrices = {} # per object each frame

    # save IK controls world matrices
    for f in range(int(startFrame), int(endFrame)+1):
        cmds.currentTime(f)

        for i, ctrl in enumerate(ikControls):
            if ctrl not in tmpMatrices:
                tmpMatrices[ctrl] = {}

            m = cmds.xform(ctrl, q=True, ws=True, m=True)

            if i == len(ikControls)-1:
                fixt = makeSurfaceTransform(f"{ctrl}_fix_surface_tmp", fixSurface, ikParams[i], 0.5)
                endt = makeSurfaceTransform(f"{ctrl}_fix_surface_tmp", fixSurface, 0.99, 0.5)
                q1 = om.MTransformationMatrix(om.MMatrix(cmds.xform(fixt, q=True, m=True))).rotation(asQuaternion=True)
                q2 = om.MTransformationMatrix(om.MMatrix(cmds.xform(endt, q=True, m=True))).rotation(asQuaternion=True)
                q = q1.inverse() * q2
                cmds.delete([fixt, endt])
                
                trm = om.MTransformationMatrix(om.MMatrix(m))
                trm.rotateBy(q, om.MSpace.kWorld)
                m = list(trm.asMatrix())

            tmpMatrices[ctrl][f] = m

    # set ik animation
    for f in range(int(startFrame), int(endFrame)+1):
        cmds.currentTime(f)

        # reset fk controls animation
        for ctrl in fkControls:
            for a in ["tx", "ty", "tz", "rx", "ry", "rz"]:
                attr = proxy.plug(f"{ctrl}.{a}")
                if attr.get(settable=True):
                    attr.set(0)
                    cmds.setKeyframe(str(attr))

        for ctrl in ikControls:
            cmds.xform(ctrl, ws=True, m=tmpMatrices[ctrl][f])
            cmds.setKeyframe(ctrl)

    cmds.keyTangent(fkControls + ikControls, t=(startFrame, endFrame + 1), itt="auto", ott="auto")


def spine_bakeIKtoFK(object, startFrame=None, endFrame=None):
    """Bake spine animation from IK to FK over the given or selected timeline range."""
    if startFrame is None or endFrame is None:
        result = getFrameRange()
        if result is None:
            cmds.warning("spine_bakeIKtoFK: range must be selected on timeline to bake")
            return
        startFrame, endFrame = result

    moduleInfo = getModuleInfo(object)
    if not moduleInfo:
        return

    fkControls = getSpineControls(moduleInfo, "fk")
    ikControls = getSpineControls(moduleInfo, "ik")

    fixSurface = moduleInfo.getAttr("fix_surface").node
    fkSurface = moduleInfo.getAttr("fk_surface").node

    params = json.loads(moduleInfo.getAttr("params"))
    fkParams = [param for _, param in params["fk"]]
    fkParams[-1] = 0.999 # last FK control should be oriented by the end of the surface

    tmpData = {}

    for ctrl, param in zip(fkControls, fkParams):
        fkt = makeSurfaceTransform(f"{ctrl}_fk_surface_tmp", fkSurface, param, 0.5)
        fixt = makeSurfaceTransform(f"{ctrl}_fix_surface_tmp", fixSurface, param, 0.5)

        tmpData[ctrl] = {}
        tmpData[ctrl]["offsetMatrix"] = om.MMatrix(proxy.plug(f"{ctrl}.worldMatrix[0]").get()) * om.MMatrix(proxy.plug(f"{fkt}.worldInverseMatrix[0]").get())
        tmpData[ctrl]["fix"] = fixt
        tmpData[ctrl]["matrices"] = {}

        cmds.delete(fkt)

    # save matrices per frame
    for f in range(int(startFrame), int(endFrame)+1):
        cmds.currentTime(f)

        for ctrl in tmpData:
            tmpData[ctrl]["matrices"][f] = list(tmpData[ctrl]["offsetMatrix"] * om.MMatrix(proxy.plug(f"{tmpData[ctrl]['fix']}.worldMatrix[0]").get()))

    for ctrl in tmpData:
        cmds.delete(tmpData[ctrl]["fix"])

    # set fk animation
    for f in range(int(startFrame), int(endFrame)+1):
        cmds.currentTime(f)

        for ctrl in ikControls:
            for a in ["tx", "ty", "tz", "rx", "ry", "rz"]:
                attr = proxy.plug(f"{ctrl}.{a}")
                if attr.get(settable=True):
                    attr.set(0)
                    cmds.setKeyframe(str(attr))

        for ctrl in fkControls:
            cmds.xform(ctrl, ws=True, m=tmpData[ctrl]["matrices"][f])
            cmds.setKeyframe(ctrl)

    cmds.keyTangent(fkControls + ikControls, t=(startFrame, endFrame + 1), itt="auto", ott="auto")
