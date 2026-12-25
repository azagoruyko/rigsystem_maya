<module name="RigDagPose" muted="0" uid="6ad92a7aa41d443e9151014cc7b61115">
<run><![CDATA[from rigsystem import proxy
cmds = proxy.cmds

controls = "controls"
skeleton = "skeleton"
dagPose = "rig_dagPose"

if cmds.objExists(dagPose):
    cmds.delete(dagPose)

ctrls = [t for t in cmds.listRelatives(controls, ad=True, c=True, type="transform") if t.endswith("_control")]
jnts = cmds.listRelatives(skeleton, ad=True, c=True, type="joint")
cmds.select(ctrls + jnts)

cmds.dagPose(g=True, s=True, n=dagPose, sl=True)
cmds.select(cl=True)]]></run>
<doc><![CDATA[## Summary
Creates a bind/rest DAG pose node named **`rig_dagPose`** that captures the current local transforms of every rig control curve and every joint under the module's control and skeleton hierarchies. This snapshot lets the rig be reset to its default rest pose after posing or animation.

## Inputs
- **Controls Group (`controls`, attribute `controls = "controls"`)**: Transform node whose descendant transforms whose names end in `_control` are collected as the rig's control curves. Only transform children ending with `_control` are included in the pose.
- **Skeleton Group (`skeleton`, attribute `skeleton = "skeleton"`)**: Transform node whose descendant joints (type `joint`) are collected as the rig's joint hierarchy.
- **Dag Pose Name (`dagPose`, attribute `dagPose = "rig_dagPose"`)**: Name used when creating the pose node.

## Outputs
- **DAG Pose Node (`rig_dagPose`)**: A DAG pose node that stores the rest transforms of all collected controls and joints. It can later be used with `cmds.dagPose("rig_dagPose", r=True)` (or `-restore`) to reset the rig to the captured state.

## Usage
- Build the rig first so that the `controls` and `skeleton` groups exist and contain the expected `*_control` transforms and joints.
- Execute the module to create the `rig_dagPose` snapshot; selection is cleared afterward, leaving no active selection.
- Restore the rig to this baseline at any time with `cmds.dagPose("rig_dagPose", r=True)` (reset to saved rest) or `cmds.goToBindPose()`-style workflows that reference this pose node.]]></doc>
</module>