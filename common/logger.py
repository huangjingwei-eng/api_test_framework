import logging
import os
from config.settings import Config

def get_logger(name="api"):
    #创建文件夹，文件夹存在时不创建
    os.makedirs(Config.LOG_DIR, exist_ok=True)

    #创建一个名称为name的logger
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    #从配置文件获取日志的级别并进行配置
    logger.setLevel(Config.LOG_LEVEL)

    #设置日志格式
    formatter = logging.Formatter(
        "%(name)s | %(asctime)s | %(levelname)s | %(filename)s:%(lineno)d | %(message)s"
    )

    # 进行控制台日志配置
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(Config.STREAM_LOG_LEVEL)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    # 日志文件的日志配置
    file_handle = logging.FileHandler(os.path.join(Config.LOG_DIR,'logs.txt'),encoding='utf-8')
    file_handle.setLevel(Config.FILE_LOG_LEVEL)
    file_handle.setFormatter(formatter)
    logger.addHandler(file_handle)

    return logger


logger = get_logger()