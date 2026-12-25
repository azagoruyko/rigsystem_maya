<module name="BipedFinishing" muted="0" uid="e536a7df411640bda73a205a15293848">
<run><![CDATA[from rigsystem import proxy, rig_utils
cmds = proxy.cmds

if @mode == 1: # run
    cmds.hide(cmds.ls("*_average_group") or [])
    
    for side in ["L", "R"]:
        cmds.addAttr(f"{side}_arm_options_control.ikfk", e=True, dv=1)
        proxy.node(f"{side}_arm_options_control").ikfk.set(1)
        proxy.node(f"{side}_leg_footroll_control").angle.set(@footAngle, k=False, l=True)

        for typ in ["arm", "leg"]:
            proxy.node(f"{side}_{typ}_ik_control").stretch.set(1)
            proxy.node(f"{side}_{typ}_ik_polevector_control").stretch.set(1)   
            ]]></run>
<doc><![CDATA[## Summary
The **bipedFinishing** module finalizes a biped rig by applying user‑defined foot roll angles, enabling IK/FK blending on arm controls, activating stretch on all arm and leg IK chains, organizing visibility sets for controls and bend rigs, and hiding default helper groups. It prepares the rig for animation and export by locking and grouping relevant nodes.

## Inputs
- **`mode`** (`radioButton`):  
  - `0` – *Helpers* (no action).  
  - `1` – *Run* (execute finishing steps).  
- **`footAngle`** (`lineEdit`): Desired angle (in degrees) to set on the left and right leg foot‑roll controls (`L_leg_footroll_control`, `R_leg_footroll_control`).  
- **Existing rig nodes** (implicit inputs):  
  - Foot roll controls (`*_footroll_control`).  
  - Arm options controls (`*_arm_options_control`).  
  - IK and pole‑vector controls for arms and legs (`*_ik_control`, `*_ik_polevector_control`).  
  - Visibility sets (`*_visible_set`, `*_others_set`, `*_controls_group`, `*_others_group`, `*_fingers_controls_group`).  
  - Bend rig groups (`*_bendRig_controls_group`, `*_bend_control_null`).  
  - Helper groups (`*_average_group`).

## Outputs
- **Attribute adjustments**:  
  - Sets `ikfk` on arm options controls to `1` and adds a default value attribute.  
  - Enables `stretch` on all arm and leg IK and pole‑vector controls.  
  - Sets the foot roll angle on both leg foot‑roll controls.  
- **Visibility sets**:  
  - Adds control groups to existing visibility sets (`*_visible_set`).  
  - Creates a `bends_visible_set` containing all bend rig groups, tags it with a `type` attribute, and adds it to the global `visible_sets` or `sets` collection.  
- **Node visibility**: Hides all `*_average_group` and the newly created `bends_visible_set` by default.  
- **No new control nodes** are created; the module only modifies and organizes existing rig elements.

## Usage
1. **Prepare the rig**: Ensure all required control nodes and visibility sets exist (created by earlier rig‑building modules).  
2. **Configure the module**:  
   - Set **`mode`** to **`Run`**.  
   - Enter the desired **`footAngle`** value (e.g., `-15` for a slight foot roll).  
3. **Execute**: Run the module. It will apply the foot roll angle, enable IK/FK blending on arms, activate stretch on all IK chains, organize visibility sets, and hide helper groups.  
4. **Verify**: Check that the visibility sets contain the correct control groups and that the `bends_visible_set` is hidden by default.  
5. **Export**: The rig is now ready for animation or asset export, with all finishing adjustments applied.]]></doc>
<attributes>
<attr name="mode" template="radioButton" category="General" connect=""><![CDATA[{"current": 1, "items": ["Helpers", "Run"], "default": "current"}]]></attr>
<attr name="footAngle" template="lineEditAndButton" category="General" connect=""><![CDATA[{"value": 10, "placeholder": "", "buttonCommand": "print(\"Hello, world!\")", "buttonLabel": "Button", "buttonEnabled": false, "min": 0, "max": 100, "validator": 0, "default": "value"}]]></attr>
</attributes>
<children>
<module name="rigDagPose" muted="0" uid="6ad92a7aa41d443e9151014cc7b61115">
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
</children>
</module>