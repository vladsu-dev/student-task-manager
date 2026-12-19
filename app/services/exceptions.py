class BackupLimitError(Exception):
    """Число задач превышает допустимый размер резервной копии"""


class TaskNotFoundError(Exception):
    """Сигнал, что задача с указанным ID не найдена"""


class InvalidDateRangeError(Exception):
    """Сигнал о неверном порядке границ периода"""
