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
    # setup 步骤缓存目录（登录等受限依赖接口的 token 跨 worker 共享）
    CACHE_DIR = os.path.join(BASE_PATH,'.cache')

    LOG_LEVEL = 'INFO'
    STREAM_LOG_LEVEL = 'INFO'
    FILE_LOG_LEVEL = 'DEBUG'

    # 限流重试：响应状态码命中 RETRY_STATUS_CODES 时自动退避重试
    RETRY_STATUS_CODES = {429}
    RETRY_TIMES = 3
    RETRY_BACKOFF_BASE = 1.0















