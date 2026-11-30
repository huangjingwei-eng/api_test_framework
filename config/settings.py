import os

#获取项目文件夹绝对路径
BASE_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class Config:
    #测试服务器地址，暂时未支持自动切换
    BASE_URL = 'https://serverest.dev'
    TIME_OUT = 10

    DATA_DIR = os.path.join(BASE_PATH,'data')
    COMMON_DIR = os.path.join(BASE_PATH,'common')
    CONFIG_DIR = os.path.join(BASE_PATH,'config')
    LOG_DIR = os.path.join(BASE_PATH,'logs')
    REPORT_DIR = os.path.join(BASE_PATH,'reports')
    ALLURE_RESULT_DIR = os.path.join(REPORT_DIR,'allure-results')

    LOG_LEVEL = 'INFO'
    STREAM_LOG_LEVEL = 'INFO'
    FILE_LOG_LEVEL = 'DEBUG'















