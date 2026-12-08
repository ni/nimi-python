class MeasurementStats:
    def __init__(self, result=0.0, mean=0.0, stdev=0.0, min_val=0.0, max_val=0.0, num_in_stats=0):
        self._result = result
        self._mean = mean
        self._stdev = stdev
        self._min_val = min_val
        self._max_val = max_val
        self._num_in_stats = num_in_stats

        self._channel = None
        self._record = None

    @property
    def result(self):
        """The resulting measurement."""
        return self._result

    @property
    def mean(self):
        """The mean scalar value of all of the measurements in the statistics."""
        return self._mean

    @property
    def stdev(self):
        """The standard deviation of the measurements in the statistics."""
        return self._stdev

    @property
    def min_val(self):
        """The smallest measurement in the statistics."""
        return self._min_val

    @property
    def max_val(self):
        """The largest measurement in the statistics."""
        return self._max_val

    @property
    def num_in_stats(self):
        """The number of measurements in the statistics."""
        return self._num_in_stats

    @property
    def channel(self):
        """The channel from which the result was acquired."""
        return self._channel

    @property
    def record(self):
        """The record number of the result."""
        return self._record

    def _set_channel_and_record(self, channel, record):
        self._channel = channel
        self._record = record

    def __repr__(self):
        parameter_list = [
            f'result={self.result}',
            f'mean={self.mean}',
            f'stdev={self.stdev}',
            f'min_val={self.min_val}',
            f'max_val={self.max_val}',
            f'num_in_stats={self.num_in_stats}'
        ]

        return '{}({})'.format(self.__class__.__name__, ', '.join(parameter_list))

    def __str__(self):
        row_format_g = '{:<20}: {:,.6g}\n'
        row_format_d = '{:<20}: {:,}\n'
        row_format_s = '{:<20}: {:}\n'

        string_representation = ''
        if self.channel is not None:
            string_representation += row_format_s.format('Channel', self.channel)
        if self.record is not None:
            string_representation += row_format_d.format('Record', self.record)

        string_representation += row_format_g.format('Result', self.result)
        string_representation += row_format_g.format('Mean', self.mean)
        string_representation += row_format_g.format('Standard Deviation', self.stdev)
        string_representation += row_format_g.format('Minimum Value', self.min_val)
        string_representation += row_format_g.format('Maximum Value', self.max_val)
        string_representation += row_format_d.format('Number in Stats', self.num_in_stats)

        return string_representation
