import maya.api.OpenMaya as om

from rigsystem import proxy
from rigsystem.rig_utils import matrix
from rigsystem.rig_utils.naming import findSymmetricName, isRightSide
from rigsystem.rig_utils.moduleInfo import ModuleInfo
from . import bake, dagPose

cmds = proxy.cmds

MIRROR_PIVOTS = ["M_spine_fk_1_control", "M_spine_ik_2_control", "main_control"]


def _mirrorReferences(src, dest, pivot):
    """Resolve source and destination spaces in the character namespace."""
    if pivot == "world":
        return None, None

    if pivot == "parent":
        return src.getParent(fullPath=True), dest.getParent(fullPath=True)

    namespace = src.namespace()
    name = pivot if ":" in pivot or "|" in pivot else namespace + pivot
    if not cmds.objExists(name) or not cmds.objectType(name, isAType="transform"):
        raise ValueError(f"Mirror pivot does not exist: {name}")

    reference = proxy.node(name)
    other = findSymmetricName(reference.localName())
    if src == dest or other == reference.localName():
        return reference, reference

    otherName = reference.namespace() + other
    if not cmds.objExists(otherName):
        return reference, reference

    counterpart = proxy.node(otherName)
    if isRightSide(src.localName()) != isRightSide(reference.localName()):
        return counterpart, reference

    return reference, counterpart


def _savedBase(poseCache, ctrl, reference, pivot):
    """Read the bind transform relative to the chosen pivot."""
    world = poseCache[str(ctrl)]
    if reference is None:
        return world

    referenceBase = poseCache.get(str(reference))
    if referenceBase is not None:
        return world * referenceBase.inverse()

    if pivot == "parent":
        # Offset groups are often absent from the pose, but Maya saves local matrices.
        members = cmds.listConnections(ctrl.message, destination=True, source=False,
                                       type="dagPose", plugs=True) or []
        for member in members:
            if member.startswith(ctrl.namespace() + "rig_dagPose.members["):
                return om.MMatrix(cmds.getAttr(member.replace(".members[", ".xformMatrix[")))

    return world


def _samplePose(path, offset, reflection, sourcePivot):
    """Read the source before either side changes."""
    pose = path.inclusiveMatrix()
    if sourcePivot is not None:
        pose = pose * sourcePivot.inclusiveMatrixInverse()

    return offset * pose * reflection


def _applyPose(dest, pose, destPivot):
    """Resolve the destination against the current pivot after upstream edits."""
    if destPivot is not None:
        pose = pose * destPivot.inclusiveMatrix()

    cmds.xform(dest, worldSpace=True, matrix=list(pose))


def _customChannels(ctrl):
    """Collect scalar user channels exposed to the animator."""
    keyable = cmds.listAttr(ctrl, userDefined=True, scalar=True, keyable=True) or []
    visible = cmds.listAttr(ctrl, userDefined=True, scalar=True, channelBox=True) or []
    return set(keyable + visible)


def _reflectionMatrix(planeNormal, planePoint):
    """Build the shared reflection once for the entire selection."""
    planeNormal = om.MVector(planeNormal)
    if not planeNormal.length():
        raise ValueError("Mirror normal cannot be zero")

    frame = om.MVector.kXaxisVector.rotateTo(planeNormal.normal()).asMatrix()
    origin = om.MTransformationMatrix()
    if planePoint is not None:
        origin.setTranslation(om.MVector(planePoint), om.MSpace.kTransform)

    toReference = frame * origin.asMatrix()
    return toReference.inverse() * matrix.flipXAxisMatrix(om.MMatrix()) * toReference


def _mirrorPair(poseCache, srcCtrl, reflection, pivot):
    """Prepare the offset and reference paths for one pair."""
    if str(srcCtrl) not in poseCache:
        cmds.warning(f"No world matrix for {srcCtrl} in pose cache. Skipping mirror.")
        return None

    destCtrl = proxy.node(srcCtrl.namespace() + findSymmetricName(srcCtrl.localName()))
    if str(destCtrl) not in poseCache:
        cmds.warning(f"No world matrix for {destCtrl} in pose cache. Skipping mirror.")
        return None

    sourcePivot, destPivot = _mirrorReferences(srcCtrl, destCtrl, pivot)
    srcBase = _savedBase(poseCache, srcCtrl, sourcePivot, pivot)
    destBase = _savedBase(poseCache, destCtrl, destPivot, pivot)

    if pivot == "parent":
        # Carry the bind-world mirror plane between differently oriented parent axes.
        sourceParentBase = srcBase.inverse() * poseCache[str(srcCtrl)]
        destParentBase = destBase.inverse() * poseCache[str(destCtrl)]
        reflection = sourceParentBase * reflection * destParentBase.inverse()

    offset = destBase * (srcBase * reflection).inverse()
    sourcePath = sourcePivot.mdagpath if sourcePivot is not None else None
    destPath = destPivot.mdagpath if destPivot is not None else None
    return srcCtrl, destCtrl, offset, reflection, sourcePath, destPath


def _controlPairs(poseCache, controls, planeNormal, planePoint, pivot, *, exchange):
    """Prepare one operation per destination."""
    plane = _reflectionMatrix(planeNormal, planePoint)
    pairs = {}
    for ctrl in controls:
        ctrl = proxy.node(ctrl)
        if exchange and str(ctrl) in pairs:
            continue

        pair = _mirrorPair(poseCache, ctrl, plane, pivot)
        if pair is None:
            continue

        src, dest, offset, reflection, sourcePivot, destPivot = pair
        pairs[str(dest)] = pair
        if exchange and src != dest:
            pairs[str(src)] = (dest, src, offset.inverse(), reflection.inverse(), destPivot, sourcePivot)

    return list(pairs.values())


def _applyPairs(pairs, copyAttributes):
    """Sample all sources before moving any reference or counterpart."""
    poses = [_samplePose(src.mdagpath, offset, reflection, sourcePivot)
             for src, _, offset, reflection, sourcePivot, _ in pairs]
    if copyAttributes:
        controls = {ctrl for pair in pairs for ctrl in pair[:2]}
        channels = {ctrl: _customChannels(ctrl) for ctrl in controls}
        values = []
        for src, dest, *_ in pairs:
            if src == dest:
                continue

            for name in sorted(channels[src] & channels[dest]):
                plug = dest.attr(name)
                if plug.get(settable=True):
                    values.append((plug, src.attr(name).get()))

        # Switch IK/FK and parent spaces before applying world transforms.
        for plug, value in values:
            plug.set(value)

    for pair, world in zip(pairs, poses):
        _applyPose(pair[1], world, pair[-1])

    return [pair[1] for pair in pairs]


def mirrorControls(poseCache, controls, *, pivot="world", planeNormal=(1, 0, 0), planePoint=None,
                   copyAttributes=True):
    """Mirror each listed source onto its counterpart using the original poses."""
    pairs = _controlPairs(poseCache, controls, planeNormal, planePoint, pivot, exchange=False)
    return _applyPairs(pairs, copyAttributes)


def flipControls(poseCache, controls, *, pivot="world", planeNormal=(1, 0, 0), planePoint=None,
                 copyAttributes=True):
    """Exchange each listed pair once, including both sides in the result."""
    pairs = _controlPairs(poseCache, controls, planeNormal, planePoint, pivot, exchange=True)
    return _applyPairs(pairs, copyAttributes)


def flipAnimation(poseCache, controls, startFrame=None, endFrame=None, *,
                  pivot="world", planeNormal=(1, 0, 0), planePoint=None, removeRedundant=True, exchange=True):
    """Bake mirrored animation in destination cache order."""
    pairs = _controlPairs(poseCache, controls, planeNormal, planePoint, pivot, exchange=exchange)
    controls = {ctrl for pair in pairs for ctrl in pair[:2]}
    keyable = {ctrl: set(cmds.listAttr(ctrl, keyable=True, scalar=True, shortNames=True) or [])
               for ctrl in controls}
    targets = []
    plugs = []
    attributes = []
    baked = {}
    for src, dest, offset, reflection, sourcePivot, destPivot in pairs:
        channels = []
        for attr in sorted(keyable[dest]):
            destPlug = dest.attr(attr)
            if not destPlug.get(settable=True):
                continue

            if attr in bake.TR_CHANNELS:
                channels.append(attr)
            elif src != dest and attr in keyable[src]:
                sourcePlug = src.attr(attr)
                if not sourcePlug.get(settable=True):
                    continue

                attributes.append((str(sourcePlug), str(destPlug)))
                plugs.append(sourcePlug)
            else:
                continue

            if attr in bake.TR_CHANNELS and attr in keyable[src]:
                plugs.append(src.attr(attr))

            baked.setdefault(dest, []).append(attr)

        if channels:
            targets.append((src.mdagpath, str(dest), channels, offset, reflection, sourcePivot, destPivot))

    if not baked:
        return None

    interval = bake.bakeRange(plugs, startFrame, endFrame, attributes=None, includeStatic=True)
    if not interval:
        return None

    start, end = interval
    frames = [start + i for i in range(int(end - start) + 1)]
    if frames[-1] < end:
        frames.append(end)

    current = cmds.currentTime(query=True)
    autoKey = cmds.autoKeyframe(query=True, state=True)
    cmds.undoInfo(openChunk=True, chunkName="Flip Animation")
    try:
        cmds.autoKeyframe(state=False)
        # Sample the entire range before keys can affect subsequent frames.
        samples = []
        for frame in frames:
            cmds.currentTime(frame)
            values = [cmds.getAttr(source) for source, _ in attributes]
            poses = [_samplePose(path, offset, reflection, sourcePivot)
                     for path, _, _, offset, reflection, sourcePivot, _ in targets]
            samples.append((values, poses))

        for frame, (values, poses) in zip(frames, samples):
            cmds.currentTime(frame)
            # Evaluate all switches before solving any control in reference space.
            for (_, plug), value in zip(attributes, values):
                cmds.setAttr(plug, value)
                cmds.setKeyframe(plug)

            for target, world in zip(targets, poses):
                dest, channels = target[1:3]
                _applyPose(dest, world, target[-1])
                cmds.setKeyframe(dest, attribute=channels, minimizeRotation=True)

        if removeRedundant:
            for dest, channels in baked.items():
                bake.removeRedundantKeys([dest], interval=interval, attributes=channels)

    finally:
        cmds.currentTime(current)
        cmds.autoKeyframe(state=autoKey)
        cmds.undoInfo(closeChunk=True)

    return interval


def mirrorAnimation(poseCache, controls, startFrame=None, endFrame=None, **options):
    """Bake the source side onto its counterpart without exchanging sides."""
    return flipAnimation(poseCache, controls, startFrame, endFrame, exchange=False, **options)


def getControlsAndPivot(moduleInfo):
    """Return controls in solve order and the mirror pivot for this module."""
    moduleType = moduleInfo.getAttr("type")

    if moduleType in ("limb", "leg", "quadLeg"):
        limb = moduleInfo if moduleType == "limb" else ModuleInfo(moduleInfo.getAttr("limb").node)
        names = ("options", "fk1", "fk2", "fk3", "ik", "polevector")
        controls = [limb.getAttr(name).node for name in names]

        if moduleType == "limb":
            shoulder = moduleInfo.node.namespace() + moduleInfo.node.localName().split("_")[0] + "_shoulder_control"
            if cmds.objExists(shoulder):
                controls.insert(0, proxy.node(shoulder))

            return controls, "M_spine_ik_2_control"

        for name in ("footroll", "seamless_toe_fk", "seamless_toe_ik"):
            if moduleInfo.hasAttr(name):
                controls.append(moduleInfo.getAttr(name).node)

        pivot = "M_spine_fk_1_control"
        if moduleType == "quadLeg":
            pivot = "M_spine_ik_2_control" if "_front_" in moduleInfo.node.localName() else "M_spine_ik_1_control"

        return controls, pivot

    if moduleType == "fingers":
        controls = []
        index = 1
        while moduleInfo.hasAttr(f"control{index}"):
            controls.append(moduleInfo.getAttr(f"control{index}").node)
            index += 1

        return controls, "parent"

    if moduleType == "spine":
        controls = []
        for prefix in ("fk", "ik", "fix"):
            index = 1
            while moduleInfo.hasAttr(f"{prefix}{index}"):
                controls.append(moduleInfo.getAttr(f"{prefix}{index}").node)
                index += 1

            if prefix == "fk" and moduleInfo.hasAttr("hip"):
                controls.append(moduleInfo.getAttr("hip").node)

        return controls, "main_control"

    if moduleType == "head":
        names = ("options", "seamless_neck_fk", "seamless_head_fk", "seamless_head_ik")
        controls = [moduleInfo.getAttr(name).node for name in names if moduleInfo.hasAttr(name)]
        return controls, "M_spine_ik_2_control"

    return None


def _modulePoseCache(moduleInfo):
    """Read the character's saved pose once per menu action."""
    pose = moduleInfo.node.namespace() + "rig_dagPose"
    if not cmds.objExists(pose):
        cmds.warning(f"Missing control pose: {pose}")
        return None

    return dagPose.poseMatrices(pose)


def mirrorByModuleInfo(moduleInfo):
    """Mirror the module pose onto its counterpart."""
    preset = getControlsAndPivot(moduleInfo)
    if preset is None:
        return None

    controls, pivot = preset
    cache = _modulePoseCache(moduleInfo)
    if cache:
        return mirrorControls(cache, controls, pivot=pivot)


def flipByModuleInfo(moduleInfo):
    """Exchange the two module poses."""
    preset = getControlsAndPivot(moduleInfo)
    if preset is None:
        return None

    controls, pivot = preset
    cache = _modulePoseCache(moduleInfo)
    if cache:
        return flipControls(cache, controls, pivot=pivot)


def mirrorAnimationByModuleInfo(moduleInfo):
    """Bake the module animation onto its counterpart."""
    preset = getControlsAndPivot(moduleInfo)
    if preset is None:
        return None

    controls, pivot = preset
    cache = _modulePoseCache(moduleInfo)
    if cache:
        return mirrorAnimation(cache, controls, pivot=pivot)


def flipAnimationByModuleInfo(moduleInfo):
    """Exchange animation between the module and its counterpart."""
    preset = getControlsAndPivot(moduleInfo)
    if preset is None:
        return None

    controls, pivot = preset
    cache = _modulePoseCache(moduleInfo)
    if cache:
        return flipAnimation(cache, controls, pivot=pivot)


def showMirrorWindow(poseCache):
    """Edit a list of controls independently of the current pivot selection."""
    window = "rigSystemMirrorOptions"
    if cmds.window(window, exists=True):
        cmds.deleteUI(window)

    cmds.window(window, title="Mirror / Flip", sizeable=False, resizeToFitChildren=True)
    cmds.frameLayout(labelVisible=False, borderVisible=False, marginWidth=7, marginHeight=6)
    layout = cmds.columnLayout(adjustableColumn=True, rowSpacing=4, width=420)
    def selectControls(*_):
        """Select highlighted controls in Maya."""
        selected = cmds.textScrollList(controlList, query=True, selectItem=True) or []
        cmds.select(selected, replace=True)

    controlList = cmds.textScrollList(allowMultiSelection=True, height=138, selectCommand=selectControls)
    cmds.text(label="Mirror parents first, then children.", align="left", font="smallPlainLabelFont")

    def updateControls(names):
        """Display the exact inputs used by all three operations."""
        cmds.textScrollList(controlList, edit=True, removeAll=True)
        if names:
            cmds.textScrollList(controlList, edit=True, append=names)

    def useSelection(*_, append=False):
        """Read selected controls from this character and preserve selection order."""
        selected = cmds.ls(selection=True, type="transform") or []
        names = [name for name in selected if name in poseCache and name.endswith("_control")]
        if append:
            current = cmds.textScrollList(controlList, query=True, allItems=True) or []
            names = list(dict.fromkeys(current + names))

        updateControls(names)

    def removeControls(*_):
        """Remove selected Maya controls from the list."""
        names = cmds.textScrollList(controlList, query=True, allItems=True) or []
        removed = set(cmds.ls(selection=True, type="transform") or [])
        if removed:
            updateControls([name for name in names if name not in removed])

    popup = cmds.popupMenu(parent=controlList, button=3)
    cmds.menuItem(parent=popup, label="Use selection", command=useSelection)
    cmds.menuItem(parent=popup, label="Add selection", command=lambda *_: useSelection(append=True))
    cmds.menuItem(parent=popup, label="Remove selection", command=removeControls)
    cmds.menuItem(parent=popup, divider=True)
    cmds.menuItem(parent=popup, label="Clear", command=lambda *_: updateControls([]))
    useSelection()
    cmds.separator(style="in", height=4)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnWidth2=(64, 356))
    cmds.text(label="Pivot", font="boldLabelFont", align="left")
    menu = cmds.optionMenu(height=27)
    namespace = proxy.node(next(iter(poseCache))).namespace() if poseCache else ""
    for name in MIRROR_PIVOTS:
        if poseCache and cmds.objExists(namespace + name):
            cmds.menuItem(label=name)

    for label in ("parent", "world", "Custom"):
        cmds.menuItem(label=label)

    cmds.setParent(layout)
    field = cmds.textFieldButtonGrp(buttonLabel="Use Selected", columnWidth2=(300, 120),
                                    adjustableColumn=1, manage=False)

    def updatePivot(value):
        """Show the node picker only for a custom pivot."""
        cmds.textFieldButtonGrp(field, edit=True, manage=value == "Custom")
        cmds.window(window, edit=True, resizeToFitChildren=True)

    def pickPivot(*_):
        """Use the last selected transform or joint as the custom pivot."""
        selected = cmds.ls(selection=True, transforms=True) or []
        if not selected:
            cmds.warning("Select a pivot transform or joint.")
            return

        cmds.optionMenu(menu, edit=True, value="Custom")
        updatePivot("Custom")
        cmds.textFieldButtonGrp(field, edit=True, text=selected[-1])

    def apply(operation):
        """Apply the chosen pivot to all controls listed in the window."""
        controls = cmds.textScrollList(controlList, query=True, allItems=True) or []
        if not controls:
            cmds.warning("Add controls to the mirror list first.")
            return

        pivot = cmds.optionMenu(menu, query=True, value=True)
        if pivot == "Custom":
            pivot = cmds.textFieldButtonGrp(field, query=True, text=True).strip()
            if not pivot:
                cmds.warning("Enter a pivot node or use the selection.")
                return

        cmds.undoInfo(openChunk=True, chunkName="Mirror / Flip")
        try:
            selected = set(controls)
            ordered = [name for name in poseCache if name in selected]
            operation(poseCache, ordered, pivot=pivot)
        finally:
            cmds.undoInfo(closeChunk=True)

    cmds.optionMenu(menu, edit=True, changeCommand=updatePivot)
    cmds.textFieldButtonGrp(field, edit=True, buttonCommand=pickPivot)
    cmds.separator(style="in", height=4)
    cmds.rowColumnLayout(numberOfColumns=3, columnWidth=[(1, 136), (2, 136), (3, 136)],
                         columnSpacing=[(2, 6), (3, 6)])
    cmds.button(label="Mirror Pose", height=34, backgroundColor=(0.22, 0.39, 0.49),
                command=lambda *_: apply(mirrorControls))
    cmds.button(label="Flip Pose", height=34, command=lambda *_: apply(flipControls))
    cmds.button(label="Flip Animation", height=34, command=lambda *_: apply(flipAnimation))

    cmds.showWindow(window)
    return window
