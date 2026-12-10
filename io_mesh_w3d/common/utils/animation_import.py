# <pep8 compliant>
# Written by Stephan Vedder and Michael Schnabel

import bpy
from ...w3d.adaptive_delta import decode
from ...common.structs.animation import *
from ...w3d.structs.compressed_animation import *
from ...common.utils.helpers import iter_action_fcurves


def is_roottransform(channel):
    return channel.pivot == 0


def is_translation(channel):
    return channel.type < 3


def is_visibility(channel):
    return isinstance(channel, AnimationBitChannel) or channel.type == CHANNEL_VIS


def get_bone(context, rig, hierarchy, channel):
    if is_roottransform(channel):
        if is_visibility(channel):
            context.warning(
                f'armature \'{hierarchy.name()}\' might have been hidden due to visibility animation channels!')
        return rig

    if channel.pivot >= len(hierarchy.pivots):
        context.warning(
            f'animation channel for bone with ID \'{channel.pivot}\' is invalid -> armature has only {len(hierarchy.pivots)} bones!')
        return None
    pivot = hierarchy.pivots[channel.pivot]

    if is_visibility(channel) and pivot.name in rig.data.bones:
        return rig.data.bones[pivot.name]
    return rig.pose.bones[pivot.name]


def setup_animation(animation):
    bpy.context.scene.render.fps = animation.header.frame_rate
    bpy.context.scene.frame_start = 0
    bpy.context.scene.frame_end = animation.header.num_frames - 1


def set_translation(bone, index, frame, value):
    bone.location[index] = value
    bone.keyframe_insert(data_path='location', index=index, frame=frame)


def set_rotation(bone, frame, value):
    bone.rotation_quaternion = value
    bone.keyframe_insert(data_path='rotation_quaternion', frame=frame)


def take_shortest_path(previous, value):
    # the engine interpolates rotations along the shortest path, blender interpolates the quaternion components
    if previous is not None and previous.dot(value) < 0:
        return -value
    return value


def set_visibility(context, bone, frame, value):
    if isinstance(bone, bpy.types.Bone):
        if bpy.app.version != (4, 4, 3):  # TODO fix 4.4.3
            bone.visibility = value
            bone.keyframe_insert(data_path='visibility', frame=frame)
        else:
            context.warning(f'bone visibility channels are currently not supported for blender 4.4.3!')
    else:
        bone.hide_viewport = bool(value)
        bone.keyframe_insert(data_path='hide_viewport', frame=frame)


def set_keyframe(context, bone, channel, frame, value, previous=None):
    if is_visibility(channel):
        set_visibility(context, bone, frame, value)
    elif is_translation(channel):
        set_translation(bone, channel.type, frame, value)
    else:
        value = take_shortest_path(previous, value)
        set_rotation(bone, frame, value)
    return value


def keyed_path(bone, channel):
    if is_visibility(channel):
        return bone.path_from_id('visibility' if isinstance(bone, bpy.types.Bone) else 'hide_viewport')
    return bone.path_from_id('location' if is_translation(channel) else 'rotation_quaternion')


def apply_timecoded(context, bone, channel, step_keys):
    previous = None
    for i, key in enumerate(channel.time_codes):
        previous = set_keyframe(context, bone, channel, key.time_code, key.value, previous)
        # the flag marks a 'binary movement' key: the engine holds the previous key's value until this key
        if key.interpolated and i > 0:
            index = channel.type if is_translation(channel) else None
            step_keys.add((keyed_path(bone, channel), index, channel.time_codes[i - 1].time_code))


def apply_motion_channel_time_coded(context, bone, channel):
    previous = None
    for datum in channel.data:
        previous = set_keyframe(context, bone, channel, datum.time_code, datum.value, previous)


def apply_motion_channel_adaptive_delta(context, bone, channel):
    data = decode(channel.type, channel.vector_len, channel.num_time_codes, channel.data.scale, channel.data.data)
    previous = None
    for i in range(channel.num_time_codes):
        previous = set_keyframe(context, bone, channel, i, data[i], previous)


def apply_adaptive_delta(context, bone, channel):
    data = decode(channel.type, channel.vector_len, channel.num_time_codes, channel.scale, channel.data)
    previous = None
    for i in range(channel.num_time_codes):
        previous = set_keyframe(context, bone, channel, i, data[i], previous)


def apply_uncompressed(context, bone, channel, step_keys):
    previous = None
    for index in range(channel.last_frame - channel.first_frame + 1):
        data = channel.data[index]
        frame = index + channel.first_frame
        previous = set_keyframe(context, bone, channel, frame, data, previous)
        # bit channels switch visibility on and off, only fade channels are blended
        if isinstance(channel, AnimationBitChannel):
            step_keys.add((keyed_path(bone, channel), None, frame))


def is_redundant(points, i):
    value = points[i].co.y
    if i == 0:
        return abs(points[1].co.y - value) < 1e-6
    previous = points[i - 1]
    if i == len(points) - 1:
        return abs(previous.co.y - value) < 1e-6
    following = points[i + 1]
    if previous.interpolation == 'CONSTANT':
        return points[i].interpolation == 'CONSTANT' and abs(previous.co.y - value) < 1e-6
    if points[i].interpolation != 'LINEAR':
        return False
    t = (points[i].co.x - previous.co.x) / (following.co.x - previous.co.x)
    return abs(previous.co.y + t * (following.co.y - previous.co.y) - value) < 1e-6


def remove_redundant_keys(fcurve):
    # drop keys that do not change the curve, inserting them as 'only needed' would skip keys that hold a value
    for i in reversed(range(len(fcurve.keyframe_points))):
        if len(fcurve.keyframe_points) > 1 and is_redundant(fcurve.keyframe_points, i):
            fcurve.keyframe_points.remove(fcurve.keyframe_points[i], fast=True)
    fcurve.update()


def set_interpolation(animation_data, step_keys):
    # the engine interpolates linearly between keys, blender defaults to bezier
    for fcurve in iter_action_fcurves(animation_data):
        is_boolean_curve = fcurve.data_path.endswith('hide_viewport')
        for keyframe in fcurve.keyframe_points:
            frame = int(round(keyframe.co.x))
            is_step = (fcurve.data_path, fcurve.array_index, frame) in step_keys \
                or (fcurve.data_path, None, frame) in step_keys
            keyframe.interpolation = 'CONSTANT' if is_boolean_curve or is_step else 'LINEAR'
        # the timecoded export expects all components of a rotation to share the same keys
        if fcurve.data_path.endswith(('visibility', 'hide_viewport', 'location')):
            remove_redundant_keys(fcurve)


def process_channels(context, hierarchy, channels, rig, apply_func):
    for channel in channels:
        obj = get_bone(context, rig, hierarchy, channel)
        if obj is None:
            continue

        apply_func(context, obj, channel)


def process_motion_channels(context, hierarchy, channels, rig):
    for channel in channels:
        obj = get_bone(context, rig, hierarchy, channel)
        if obj is None:
            continue

        if channel.delta_type == 0:
            apply_motion_channel_time_coded(context, obj, channel)
        else:
            apply_motion_channel_adaptive_delta(context, obj, channel)


def create_animation(context, rig, animation, hierarchy):
    if animation is None:
        return

    setup_animation(animation)

    # start new actions, otherwise the keys are added to the action of a previously imported animation
    targets = [rig, rig.data] if rig is not None else []
    for target in targets:
        if target.animation_data is not None:
            target.animation_data.action = None

    step_keys = set()
    if isinstance(animation, CompressedAnimation):
        process_channels(context, hierarchy, animation.time_coded_channels, rig,
                         lambda context, bone, channel: apply_timecoded(context, bone, channel, step_keys))
        process_channels(context, hierarchy, animation.adaptive_delta_channels, rig, apply_adaptive_delta)
        process_motion_channels(context, hierarchy, animation.motion_channels, rig)
    else:
        process_channels(context, hierarchy, animation.channels, rig,
                         lambda context, bone, channel: apply_uncompressed(context, bone, channel, step_keys))

    for target in targets:
        set_interpolation(target.animation_data, step_keys)

    if rig is not None and rig.animation_data is not None and rig.animation_data.action is not None:
        rig.animation_data.action.name = animation.header.name
    elif rig is not None and rig.data is not None and rig.data.animation_data is not None and rig.data.animation_data.action is not None:
        rig.data.animation_data.action.name = animation.header.name

    bpy.context.scene.frame_set(0)
