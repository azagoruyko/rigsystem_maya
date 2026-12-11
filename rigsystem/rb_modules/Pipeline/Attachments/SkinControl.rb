<module name="SkinControl" muted="0" uid="0f7c32b1393e4939aba1963e961af702">
<run><![CDATA[import maya.api.OpenMaya as om
import maya.cmds as cmds
import maya.mel as mel
from rigsystem import proxy

mesh = proxy.node(@mesh)
control = proxy.node(@control)

if not mesh or not control:
    error("Set a mesh transform and a control transform.")

mesh_shapes = mesh.getShapes(type="mesh", noIntermediate=True)
if not mesh_shapes:
    error("Mesh input has no visible mesh shape.")

source_skin = next((
    node for node in cmds.listHistory(str(mesh_shapes[0])) or []
    if cmds.nodeType(node) == "skinCluster"
), None)
if not source_skin:
    error("Input mesh is not skinned.")

influences = cmds.skinCluster(source_skin, query=True, influence=True) or []
if not influences:
    error("Source skinCluster has no influences.")

control_name = control.localName()
control_matrix = cmds.xform(str(control), query=True, worldSpace=True, matrix=True)

plane = cmds.polyPlane(
    name=control_name + "_skinPlane",
    width=1,
    height=1,
    subdivisionsX=1,
    subdivisionsY=1,
)[0]
cmds.xform(plane, worldSpace=True, matrix=control_matrix)
cmds.delete(plane, constructionHistory=True)


target_skin = cmds.skinCluster(
    influences, plane, tsb=True, name=control_name + "_skinCluster"
)[0]
cmds.copySkinWeights(
    sourceSkin=source_skin,
    destinationSkin=target_skin,
    noMirror=True,
    surfaceAssociation="closestPoint",
    influenceAssociation=["oneToOne", "name"],
)

existing_locators = set(cmds.ls(type="locator") or [])
existing_uv_pins = set(cmds.ls(type="uvPin") or [])
cmds.select(plane + ".f[0]", replace=True)
mel.eval("Rivet;")

new_locators = list(set(cmds.ls(type="locator") or []) - existing_locators)
if not new_locators:
    error("Maya Rivet command did not create a locator.")

rivet = proxy.node(new_locators[0]).getParent(fullPath=True)
rivet.rename(control_name + "_rivet")
proxy.node(plane) | rivet

cmds.xform(str(rivet), matrix=list(om.MMatrix()))
rivet.inheritsTransform.set(False)

new_uv_pins = sorted(set(cmds.ls(type="uvPin") or []) - existing_uv_pins)

for index, uv_pin in enumerate(new_uv_pins):
    suffix = "" if index == 0 else str(index + 1)
    cmds.rename(uv_pin, control_name + "_uvPin" + suffix)

if @addParent:
    attachment = proxy.create("transform", control_name + "_skinned", parent=control.getParent())
    cmds.matchTransform(str(attachment), str(control))
    attachment | control
else:
    attachment = control

cmds.parentConstraint(str(rivet), str(attachment), maintainOffset=True)]]></run>
<doc><![CDATA[## Summary
Builds a "skinned rivet" attachment that makes a control follow the deformation of a skinned mesh surface. It generates a small plane at the control's position, transfers the source mesh's skin weights onto it, uses Maya's Rivet command to create a locator on a deforming vertex, then parent-constrains the control to that locator so it inherits the mesh's skin deformation.

## Inputs
- **`mesh`**: Transform of the source skinned mesh. Used to locate the existing `skinCluster`, extract its influence list, and copy skin weights from it onto the generated plane. Must have a visible mesh shape and an existing skin cluster with at least one influence.
- **`control`**: Transform node that will be driven by the resulting rivet. Its name is used as a prefix for all generated nodes, and its world matrix defines the placement/orientation of the generated plane.
- **`addParent`**: Boolean flag controlling the parenting strategy. When `True`, a new transform (`<control>_skinned`) is created as the control's parent and becomes the constrained target, keeping the original control transform intact within a nested hierarchy. When `False`, the control itself is directly parent-constrained.

## Outputs
- **Rivet Locator (`<control>_rivet`)**: Locator produced by the Rivet command on the plane's first vertex. Its transform is reset to the identity matrix and `inheritsTransform` is disabled so it follows only the skin deformation pin.
- **Skinned Plane (`<control>_skinPlane`)**: Temporary poly plane skinned with the source influences; its construction history is deleted and it is parented under the rivet.
- **Target Skin Cluster (`<control>_skinCluster`)**: New skin cluster on the plane whose weights are copied from the source using `closestPoint` surface association and `oneToOne`/`name` influence matching.
- **UV Pins (`<control>_uvPin`, `<control>_uvPin2`, ...)**: uvPin nodes generated alongside the Rivet, renamed per-instance to avoid collisions.
- **Attachment Transform (`<control>_skinned`)**: Optionally created intermediate parent of the control, which carries the parent constraint to the rivet (`maintainOffset`).

## Usage
- Assign the **`mesh`** input to an already-skinned mesh transform and the **`control`** input to the transform you want to follow the mesh's deformation.
- Set **`addParent`** to `True` if you want to preserve the control's own transform and insert it under a new `<control>_skinned` parent; leave it `False` to constrain the control directly.
- Run the module — it locates the source `skinCluster`, generates the plane, copies weights via `closestPoint`, and executes the `Rivet` MEL command on `f[0]`.
- After execution, the generated rivet (with `inheritsTransform` off) drives the constrained control through a `parentConstraint` set with `maintainOffset`, so positions match at build time.
- Ensure the Rivet command is available and that the mesh has valid per-vertex skin weights, since weight transfer relies on closest-point association between the source and the single-quad plane.]]></doc>
<attributes>
<attr name="mesh" template="lineEditAndButton" category="Inputs" connect=""><![CDATA[{"value": "Scarf_geo", "placeholder": "Maya node", "buttonCommand": "import maya.cmds as cmds \nls = cmds.ls(sl=True)\nvalue = ls[0] if ls else \"\"", "buttonLabel": "<", "buttonEnabled": true, "min": 0, "max": 100, "validator": 0, "default": "value"}]]></attr>
<attr name="control" template="lineEditAndButton" category="Inputs" connect=""><![CDATA[{"value": "pCube1", "placeholder": "Maya node", "buttonCommand": "import maya.cmds as cmds \nls = cmds.ls(sl=True)\nvalue = ls[0] if ls else \"\"", "buttonLabel": "<", "buttonEnabled": true, "min": 0, "max": 100, "validator": 0, "default": "value"}]]></attr>
<attr name="addParent" template="checkBox" category="Inputs" connect=""><![CDATA[{"checked": true, "default": "checked"}]]></attr>
</attributes>
</module>