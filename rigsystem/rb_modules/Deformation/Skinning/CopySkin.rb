<module name="CopySkin" muted="0" uid="f9211b6431fe4eae97f8f06a2e7fadd9">
<run><![CDATA[import maya.mel as mel
from rigsystem import proxy

cmds = proxy.cmds


def removeUnusedInfluences(mesh):
    """Remove influences with no weight on the selected mesh."""
    cmds.select(mesh, replace=True)
    mel.eval("RemoveUnusedInfluences")


def getInfluenceList(mesh):
    """Return weighted source influences."""
    removeUnusedInfluences(mesh)
    skin = mel.eval('findRelatedSkinCluster "{}"'.format(mesh))
    return cmds.skinCluster(skin, weightedInfluence=True, query=True) or []

def applyInfluenceList(mesh, influences):
    """Reuse the destination skin and add only missing influences."""
    skin = mel.eval('findRelatedSkinCluster "{}"'.format(mesh))
    if not skin:
        return cmds.skinCluster(influences, mesh, bm=1, sm=0, tsb=True)[0]

    existing = set(cmds.skinCluster(skin, query=True, influence=True) or [])
    missing = [joint for joint in influences if joint not in existing]
    if missing:
        cmds.skinCluster(skin, edit=True, addInfluence=missing, weight=0)

    return skin

def copySkin(mesh, destinations):
    """Copy weights and clean each destination."""
    influences = getInfluenceList(mesh)
    sourceSkinCluster = mel.eval('findRelatedSkinCluster "{}"'.format(mesh))
    
    beginProgress("Copying skin weights...", len(destinations))
    try:
        for index, n in enumerate(destinations, start=1):
            destSkinCluster = applyInfluenceList(n, influences)
            cmds.copySkinWeights(ss=sourceSkinCluster, ds=destSkinCluster, noMirror=True)
            removeUnusedInfluences(n)
            stepProgress(index)

    finally:
        endProgress()

copySkin(@source_mesh, @destination_mesh)]]></run>
<doc><![CDATA[## Copy Skin
Set `source_mesh` to a skinned mesh and add target meshes to `destination_mesh`. Running the module removes unused influences from the source, then copies weights to each target using Maya’s `copySkinWeights`.

Existing skinClusters receive missing source influences before copying. The module removes unused influences from each destination after copying. Unskinned targets get a new skinCluster.]]></doc>
<attributes>
<attr name="info" template="label" category="General" connect=""><![CDATA[{"default": "text", "text": "Copies skin weights to one or more meshes."}]]></attr>
<attr name="source_mesh" template="lineEditAndButton" category="General" connect=""><![CDATA[{"value": "body_geo", "placeholder": "", "buttonCommand": "import maya.cmds as cmds\nls = cmds.ls(sl=True)\nif ls: value = ls[0]", "buttonLabel": "<", "buttonEnabled": true, "min": 0, "max": 100, "validator": 0, "default": "value"}]]></attr>
<attr name="destination_mesh" template="listBox" category="General" connect=""><![CDATA[{"items": ["Profile_plank_geo", "Profile_skincap_geo", "Profile_Nostrils_plank_geo", "nose_camera_rig_L_u_nose_grp|R_U_skintone_geo", "F_U_plank_geo", "nose_camera_rig_R_u_nose_grp|R_U_skintone_geo", "L_skincap_geo", "L_plank_geo", "L_Nostrils_plank_geo", "F_R_Nostrils_plank_geo", "F_R_plank_geo", "R_Nostrils_plank_geo", "R_plank_geo", "R_skincap_geo", "L_D_plank_geo", "L_D_skincap_geo", "L_D_Nostrils_plank_geo", "L_D_Nosewings_plank_geo", "F_D_plank_geo", "F_D_Nostrils_plank_geo", "R_D_Nosewings_plank_geo", "R_D_Nostrils_plank_geo", "R_D_skincap_geo", "R_D_plank_geo"], "default": "items"}]]></attr>
</attributes>
</module>