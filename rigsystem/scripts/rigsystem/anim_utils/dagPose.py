import maya.api.OpenMaya as om

from rigsystem import proxy


def poseMatrices(pose):
    """Return saved world matrices keyed by Maya node name, parents first."""
    pose = proxy.node(pose)
    indices = set(pose.worldMatrix.get(multiIndices=True) or [])
    matrices = {}

    for member in pose.members:
        index = member.index()
        if index not in indices:
            continue

        controls = member.inputs(plugs=False)
        if controls:
            value = pose.worldMatrix[index].get()
            if value is not None:
                matrices[controls[0]] = om.MMatrix(value)

    return {str(ctrl): matrices[ctrl] for ctrl in sorted(matrices, key=lambda ctrl: ctrl.mdagpath.length())}
