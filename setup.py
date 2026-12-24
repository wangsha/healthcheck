#!/usr/bin/env python

from setuptools import setup, find_packages

setup(name='healthcheck',
      version='1.4.0',
      description='Adds healthcheck endpoints to Flask apps',
      author='Frank Stratton',
      author_email='frank@runscope.com',
      url='https://github.com/Runscope/healthcheck',
      download_url='https://github.com/Runscope/healthcheck/tarball/1.3.2',
      packages=find_packages(exclude=('tests', 'tests.*')),
      package_data={'healthcheck': ['templates/*.html']},
      zip_safe=False,
      include_package_data=False,
      license='MIT',
      platforms='any',
      install_requires=['Flask>=2.2', 'tomli; python_version < "3.11"'],
      classifiers=('Development Status :: 5 - Production/Stable',
                   'Environment :: Web Environment',
                   'Framework :: Flask',
                   'Programming Language :: Python'))
