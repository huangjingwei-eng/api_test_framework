import os
import yaml
from config.settings import Config

def load_yaml(file_name:str):
    #判断传入的文件名还是绝对路径，是文件名称的话拼出绝对路径
    if not os.path.isabs(file_name):
        file_name = os.path.join(Config.DATA_DIR,file_name)

    #判断文件是否存在
    if not os.path.exists(file_name):
        raise FileNotFoundError(f'YAML文件不存在：{file_name}')
    print(file_name)
    #返回文件内的内容对象
    with open(file_name,'r',encoding='utf-8') as f:
        return yaml.safe_load(f)

