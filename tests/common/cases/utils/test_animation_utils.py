# <pep8 compliant>
# Written by Stephan Vedder and Michael Schnabel

import unittest
import bpy
from unittest.mock import patch
from mathutils import Vector
from io_mesh_w3d.common.utils.mesh_import import *
from io_mesh_w3d.common.utils.hierarchy_import import *
from io_mesh_w3d.common.utils.animation_import import *
from io_mesh_w3d.common.utils.animation_export import *
from tests.common.helpers.mesh import *
from tests.common.helpers.hierarchy import *
from tests.common.helpers.animation import *
from tests.w3d.helpers.compressed_animation import *
from tests.utils import *


class TestAnimationUtils(TestCase):
    def test_user_is_notified_if_mesh_is_falsely_animated(self):
        create_mesh(self, get_mesh('mesh'), get_collection())

        mesh = bpy.data.objects['mesh']
        mesh.location = Vector((0, 0, 0))
        mesh.keyframe_insert(data_path='location', index=0, frame=0)

        mesh.location = Vector((2, 2, 2))
        mesh.keyframe_insert(data_path='location', index=0, frame=2)

        with (patch.object(self, 'warning')) as warning_func:
            retrieve_animation(self, 'ani_name', get_hierarchy(), None, False)

            warning_func.assert_called_with('Mesh \'mesh\' is animated, animate its parent bone instead!')

    def test_user_is_notified_if_animation_contains_channels_for_nonexisting_bones(self):
        hierarchy = get_hierarchy()
        animation = get_animation()

        animation.channels = [get_animation_channel(type=CHANNEL_VIS, pivot=len(hierarchy.pivots))]

        rig = get_or_create_skeleton(hierarchy, get_collection())

        with (patch.object(self, 'warning')) as warning_func:
            create_animation(self, rig, animation, hierarchy)
            warning_func.assert_called_with(
                f'animation channel for bone with ID \'{len(hierarchy.pivots)}\' is invalid -> armature has only {len(hierarchy.pivots)} bones!')

        ani = retrieve_animation(self, 'ani_name', hierarchy, rig, False)

        self.assertEqual(0, len(ani.channels))

    def test_user_is_notified_if_animation_contains_channels_for_nonexisting_bones_compressed(self):
        hierarchy = get_hierarchy()
        animation = get_compressed_animation_empty()

        animation.motion_channels = [get_motion_channel(0, 0, 22, pivot=len(hierarchy.pivots))]

        rig = get_or_create_skeleton(hierarchy, get_collection())

        with (patch.object(self, 'warning')) as warning_func:
            create_animation(self, rig, animation, hierarchy)
            warning_func.assert_called_with(
                f'animation channel for bone with ID \'{len(hierarchy.pivots)}\' is invalid -> armature has only {len(hierarchy.pivots)} bones!')

        ani = retrieve_animation(self, 'ani_name', hierarchy, rig, False)

        self.assertEqual(0, len(ani.channels))

    def test_retrieve_channels_uncompressed_only_one_frame(self):
        bpy.context.scene.frame_end = 2
        bpy.context.scene.frame_end = 10

        hiera = get_hierarchy()
        rig = get_or_create_skeleton(hiera, get_collection())
        bone = rig.pose.bones[0]
        bone.location = Vector((0, 3, 0))
        bone.keyframe_insert(data_path='location', index=0, frame=3)

        ani = retrieve_animation(self, 'ani_name', hiera, rig, False)

        self.assertEqual(1, ani.channels[0].first_frame)
        self.assertEqual(10, ani.channels[0].last_frame)

    def test_roottransform_visibility_channel_roundtrip(self):
        hierarchy = get_hierarchy()
        animation = get_animation()

        animation.channels = [get_animation_channel(type=CHANNEL_VIS, pivot=0)]

        rig = get_or_create_skeleton(hierarchy, get_collection())

        with (patch.object(self, 'warning')) as warning_func:
            create_animation(self, rig, animation, hierarchy)
            warning_func.assert_called_with(
                f'armature \'{hierarchy.name()}\' might have been hidden due to visibility animation channels!')

        ani = retrieve_animation(self, 'name', hierarchy, rig, timecoded=False)

        self.assertEqual(1, len(ani.channels))
        self.assertTrue(isinstance(ani.channels[0], AnimationBitChannel))

    def test_quaternions_are_normalized_on_export_uncompressed(self):
        bpy.context.scene.frame_end = 0
        bpy.context.scene.frame_end = 10

        hiera = get_hierarchy()
        rig = get_or_create_skeleton(hiera, get_collection())
        bone = rig.pose.bones[0]
        bone.rotation_quaternion = Quaternion((10, 0, 0, 0))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=0)

        bone.rotation_quaternion = Quaternion((2, 0, -10, 0))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=5)

        bone.rotation_quaternion = Quaternion((5, 5, -5, -5))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=10)

        ani = retrieve_animation(self, 'ani_name', hiera, rig, False)

        self.assertEqual(1, len(ani.channels))
        channel = ani.channels[0]
        self.assertEqual(11, len(channel.data))
        for datum in channel.data:
            self.assertAlmostEqual(1.0, datum.magnitude, 1)

    def test_quaternions_are_normalized_on_export_timecoded(self):
        bpy.context.scene.frame_end = 0

        hiera = get_hierarchy()
        rig = get_or_create_skeleton(hiera, get_collection())
        bone = rig.pose.bones[0]
        bone.rotation_quaternion = Quaternion((10, 0, 0, 0))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=0)

        bone.rotation_quaternion = Quaternion((2, 0, -10, 0))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=5)

        bone.rotation_quaternion = Quaternion((5, 5, -5, -5))
        bone.keyframe_insert(data_path='rotation_quaternion', frame=10)

        ani = retrieve_animation(self, 'ani_name', hiera, rig, True)

        self.assertEqual(1, len(ani.time_coded_channels))
        channel = ani.time_coded_channels[0]
        self.assertEqual(3, len(channel.time_codes))
        for tc in channel.time_codes:
            self.assertAlmostEqual(1.0, tc.value.magnitude, 1)

    def import_time_coded_channel(self, type, keys, name='animation', interpolated=None):
        hierarchy = get_hierarchy()
        rig = get_or_create_skeleton(hierarchy, get_collection())
        animation = get_compressed_animation_empty()
        animation.header.name = name
        channel = TimeCodedAnimationChannel(num_time_codes=len(keys), pivot=1, type=type,
                                            vector_len=4 if type == CHANNEL_Q else 1, time_codes=[])
        for i, (frame, value) in enumerate(keys):
            channel.time_codes.append(TimeCodedDatum(
                time_code=frame, value=value, interpolated=interpolated is not None and interpolated[i]))
        animation.time_coded_channels = [channel]
        create_animation(self, rig, animation, hierarchy)
        return rig, hierarchy.pivots[1].name

    def fcurves(self, rig, bone_name, prop):
        path = f'pose.bones["{bone_name}"].{prop}'
        return sorted([fcu for fcu in iter_action_fcurves(rig.animation_data) if fcu.data_path == path],
                      key=lambda fcu: fcu.array_index)

    def test_importing_an_animation_does_not_add_keys_to_the_previously_imported_one(self):
        rig, bone_name = self.import_time_coded_channel(CHANNEL_X, [(0, 1.0), (5, 2.0)], name='first')
        first = rig.animation_data.action

        self.import_time_coded_channel(CHANNEL_Y, [(0, 3.0), (2, 4.0)], name='second')

        self.assertNotEqual(first, rig.animation_data.action)
        self.assertEqual('first', first.name)
        self.assertEqual('second', rig.animation_data.action.name)
        self.assertEqual([1], [fcu.array_index for fcu in self.fcurves(rig, bone_name, 'location')])

    def test_imported_keys_that_hold_a_value_are_kept(self):
        rig, bone_name = self.import_time_coded_channel(CHANNEL_X, [(0, 1.0), (5, 1.0), (10, 3.0)])

        fcurve = self.fcurves(rig, bone_name, 'location')[0]
        self.assertAlmostEqual(1.0, fcurve.evaluate(5), 5)
        self.assertAlmostEqual(2.0, fcurve.evaluate(7.5), 5)

    def test_imported_keys_are_interpolated_linearly(self):
        rig, bone_name = self.import_time_coded_channel(CHANNEL_X, [(0, 0.0), (10, 2.0), (20, 0.0)])

        fcurve = self.fcurves(rig, bone_name, 'location')[0]
        self.assertTrue(all(key.interpolation == 'LINEAR' for key in fcurve.keyframe_points))
        self.assertAlmostEqual(1.0, fcurve.evaluate(5), 5)

    def test_imported_rotation_keys_take_the_shortest_path(self):
        rig, bone_name = self.import_time_coded_channel(
            CHANNEL_Q, [(0, Quaternion((1.0, 0.0, 0.0, 0.0))), (10, Quaternion((-0.6, 0.0, 0.0, 0.8)))])

        fcurves = self.fcurves(rig, bone_name, 'rotation_quaternion')
        self.assertAlmostEqual(0.6, fcurves[0].evaluate(10), 5)
        self.assertAlmostEqual(-0.8, fcurves[3].evaluate(10), 5)

    def test_imported_binary_movement_keys_hold_the_previous_value(self):
        rig, bone_name = self.import_time_coded_channel(
            CHANNEL_X, [(0, 1.0), (10, 3.0), (20, 5.0)], interpolated=[False, True, False])

        fcurve = self.fcurves(rig, bone_name, 'location')[0]
        self.assertAlmostEqual(1.0, fcurve.evaluate(5), 5)
        self.assertAlmostEqual(4.0, fcurve.evaluate(15), 5)

    def visibility_fcurve(self, rig, bone_name):
        path = f'bones["{bone_name}"].visibility'
        return next(fcu for fcu in iter_action_fcurves(rig.data.animation_data) if fcu.data_path == path)

    @unittest.skipIf(bpy.app.version == (4, 4, 3), 'bone visibility channels are not supported for blender 4.4.3')
    def test_imported_visibility_fades_are_interpolated_linearly(self):
        rig, bone_name = self.import_time_coded_channel(CHANNEL_VIS, [(0, 0.0), (10, 1.0)])

        self.assertAlmostEqual(0.5, self.visibility_fcurve(rig, bone_name).evaluate(5), 5)

    @unittest.skipIf(bpy.app.version == (4, 4, 3), 'bone visibility channels are not supported for blender 4.4.3')
    def test_imported_binary_movement_visibility_keys_hold_the_previous_value(self):
        rig, bone_name = self.import_time_coded_channel(
            CHANNEL_VIS, [(0, 0.0), (10, 1.0)], interpolated=[False, True])

        self.assertAlmostEqual(0.0, self.visibility_fcurve(rig, bone_name).evaluate(5), 5)

    @unittest.skipIf(bpy.app.version == (4, 4, 3), 'bone visibility channels are not supported for blender 4.4.3')
    def test_imported_visibility_bits_switch_without_blending(self):
        hierarchy = get_hierarchy()
        rig = get_or_create_skeleton(hierarchy, get_collection())
        animation = get_animation_empty()
        animation.channels = [AnimationBitChannel(first_frame=0, last_frame=2, pivot=1, data=[True, False, True])]

        create_animation(self, rig, animation, hierarchy)

        fcurve = self.visibility_fcurve(rig, hierarchy.pivots[1].name)
        self.assertAlmostEqual(1.0, fcurve.evaluate(0.5), 5)
        self.assertAlmostEqual(0.0, fcurve.evaluate(1.5), 5)
