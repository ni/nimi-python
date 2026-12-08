#!/usr/bin/python

import argparse
import niscope
import sys


def example(resource_name, channel_names, options, vertical_range, scalar_measurement,
            reference_level_units, low_ref, mid_ref, high_ref, iterations):
    record_length = 1024
    print(f'Starting acquisition on resource {resource_name}, for {iterations} iterations.')
    with niscope.Session(resource_name=resource_name, options=options) as session:
        session.configure_vertical(range=vertical_range, coupling=niscope.VerticalCoupling.DC)
        session.configure_horizontal_timing(min_sample_rate=1000000.0, min_num_pts=record_length, ref_position=50.0, num_records=1, enforce_realtime=True)
        session.configure_trigger_immediate()

        channels = session.channels[channel_names]
        channels.meas_ref_level_units = niscope.RefLevelUnits[reference_level_units]
        channels.meas_chan_low_ref_level = low_ref
        channels.meas_chan_mid_ref_level = mid_ref
        channels.meas_chan_high_ref_level = high_ref

        acquisition_count = 0
        while acquisition_count < iterations:
            # The statistics accumulate once per acquisition, so read a new waveform before each fetch.
            channels.read(num_samples=record_length, timeout=5.0)
            stats = channels.fetch_measurement_stats(niscope.ScalarMeasurement[scalar_measurement])
            acquisition_count += 1
            for stat in stats:
                print(f'Acquisition {acquisition_count}, channel {stat.channel}: {scalar_measurement} = {stat.result:,.6g}')

        print('Completed {} acquisitions. Final statistics:'.format(acquisition_count))
        for stat in stats:
            print(f'Channel {stat.channel}:')
            print(stat)


def _main(argsv):
    parser = argparse.ArgumentParser(description='Fetches scalar measurements and their statistics from an NI digitizer.', formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument('-n', '--resource-name', default='PXI1Slot3', help='Specifies the resource name of the device to initialize')
    parser.add_argument('-m', '--scalar-measurement', default='FFT_FREQUENCY', choices=niscope.ScalarMeasurement.__members__.keys(), type=str.upper, help='The scalar measurement to be performed on each fetched waveform.')
    parser.add_argument('--reference-level-units', default='PERCENTAGE', choices=niscope.RefLevelUnits.__members__.keys(), type=str.upper, help='Specifies the units of the reference levels.')
    parser.add_argument('--low-ref', default=10.0, type=float, help='Stores the low reference level used in many scalar measurements.')
    parser.add_argument('--mid-ref', default=50.0, type=float, help='Stores the mid reference level used in many scalar measurements.')
    parser.add_argument('--high-ref', default=90.0, type=float, help='Stores the high reference level used in many scalar measurements.')
    parser.add_argument('-c', '--channels', default='0', help='Comma-separated list of channels to acquire')
    parser.add_argument('-v', '--vertical-range', default=2.0, type=float, help='Specifies the absolute value of the input range for a channel in volts.')
    parser.add_argument('--total-iterations', default=100, type=int, help='Number of acquisitions to perform before stopping.')
    parser.add_argument('-op', '--option-string', default='', type=str, help='Specifies the initial value of certain properties for the session.')
    args = parser.parse_args(argsv)
    example(args.resource_name, args.channels, args.option_string, args.vertical_range,
            args.scalar_measurement, args.reference_level_units, args.low_ref, args.mid_ref, args.high_ref, args.total_iterations)


def main():
    _main(sys.argv[1:])


def test_example():
    options = {'simulate': True, 'driver_setup': {'Model': '5164', 'BoardType': 'PXIe', }, }
    example('PXI1Slot2', '0', options, 2.0, 'FREQUENCY', 'PERCENTAGE', 10.0, 50.0, 90.0, 2)


def test_main():
    cmd_line = ['--option-string', 'Simulate=1, DriverSetup=Model:5164; BoardType:PXIe', '--total-iterations', '2', ]
    _main(cmd_line)


if __name__ == '__main__':
    main()
