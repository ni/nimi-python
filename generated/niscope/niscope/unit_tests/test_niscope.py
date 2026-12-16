import array

import niscope.measurement_stats
import niscope.waveform_info
import pytest


def test_populate_samples_info():
    waveform_infos = []
    for i in range(1, 4):
        waveform_infos.append(niscope.waveform_info.WaveformInfo())
        waveform_infos[-1]._actual_samples = i

    sample_data = array.array('d', [0, 1, 2, 3, 4, 5, 6, 7, 8])
    niscope.waveform_info._populate_samples_info(waveform_infos, sample_data, 3)

    expected = [
        array.array('d', [0]),
        array.array('d', [3, 4]),
        array.array('d', [6, 7, 8])
    ]
    for i in range(len(waveform_infos)):
        assert waveform_infos[i]._actual_samples is None
        assert waveform_infos[i].samples == expected[i]


@pytest.mark.parametrize("from_data", [False, True])
def test_waveform_info_read_only_properties(from_data):
    values = {
        "absolute_initial_x": 1.0,
        "relative_initial_x": 2.0,
        "x_increment": 3.0,
        "offset": 4.0,
        "gain": 5.0,
    }
    if from_data:
        data = niscope.waveform_info.struct_niScope_wfmInfo(actual_samples=2, reserved1=6.0, reserved2=7.0, **values)
        info = niscope.waveform_info.WaveformInfo(data=data)
        assert info._actual_samples == 2
    else:
        info = niscope.waveform_info.WaveformInfo(reserved1=6.0, reserved2=7.0, **values)
        assert info._actual_samples is None

    assert info.reserved1 == 6.0
    assert info.reserved2 == 7.0
    values.update(channel=None, record=None, samples=None)
    for name, value in values.items():
        assert getattr(info, name) == value
        with pytest.raises(AttributeError):
            setattr(info, name, value)


def test_waveform_info_populated_samples_preserve_buffer_view():
    info = niscope.waveform_info.WaveformInfo(
        data=niscope.waveform_info.struct_niScope_wfmInfo(actual_samples=2)
    )
    samples = array.array('d', [1, 2, 3])
    niscope.waveform_info._populate_samples_info([info], memoryview(samples), 3)
    niscope.waveform_info._populate_channel_and_record_info([info], [""], [0])

    assert info.samples.tolist() == [1, 2], "Samples should be truncated to actual_samples"
    samples[0] = 9
    assert info.samples[0] == 9
    assert info.channel == ""
    assert info.record == 0
    assert repr(info) == "WaveformInfo(absolute_initial_x=0.0, relative_initial_x=0.0, x_increment=0.0, offset=0.0, gain=0.0)"
    assert "Waveform Length     : 2\n" in str(info)


@pytest.mark.parametrize("info_type", [niscope.waveform_info.WaveformInfo, niscope.measurement_stats.MeasurementStats])
def test_populate_channel_and_record_info(info_type):
    waveform_infos = []
    for i in range(6):
        waveform_infos.append(info_type())

    channels = ["Dev1/4", "Dev2/2"]
    records = [0, 1, 2]
    niscope.waveform_info._populate_channel_and_record_info(waveform_infos, channels, records)

    expected_channels = ["Dev1/4", "Dev2/2"] * len(records)
    expected_records = [0, 0, 1, 1, 2, 2]

    for i in range(len(waveform_infos)):
        assert waveform_infos[i].channel == expected_channels[i]
        assert waveform_infos[i].record == expected_records[i]


def test_measurement_stats_read_only_properties():
    stats = niscope.measurement_stats.MeasurementStats(1.0, 2.0, 3.0, 4.0, 5.0, 6)
    expected = {
        "result": 1.0,
        "mean": 2.0,
        "stdev": 3.0,
        "min_val": 4.0,
        "max_val": 5.0,
        "num_in_stats": 6,
        "channel": None,
        "record": None,
    }
    for name, value in expected.items():
        assert getattr(stats, name) == value
        with pytest.raises(AttributeError):
            setattr(stats, name, value)


def test_measurement_stats_representation_after_population():
    stats = niscope.measurement_stats.MeasurementStats(1.0, 2.0, 3.0, 4.0, 5.0, 6)
    niscope.waveform_info._populate_channel_and_record_info([stats], [""], [0])

    assert repr(stats) == "MeasurementStats(result=1.0, mean=2.0, stdev=3.0, min_val=4.0, max_val=5.0, num_in_stats=6)"
    assert str(stats) == (
        "Channel             : \n"
        "Record              : 0\n"
        "Result              : 1\n"
        "Mean                : 2\n"
        "Standard Deviation  : 3\n"
        "Minimum Value       : 4\n"
        "Maximum Value       : 5\n"
        "Number in Stats     : 6\n"
    )
